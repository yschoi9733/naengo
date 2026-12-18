package com.naengo.recipe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.catchThrowable;

import java.text.Normalizer;
import java.time.Instant;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.stream.IntStream;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.dao.CannotAcquireLockException;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Testcontainers;

import com.naengo.TestcontainersConfiguration;
import com.naengo.common.error.ConcurrentSave;
import com.naengo.common.error.ConflictException;
import com.naengo.common.security.InternalApiProperties;
import com.naengo.ingredient.CreateIngredientRequest;
import com.naengo.ingredient.IngredientService;

import tools.jackson.core.json.JsonWriteFeature;
import tools.jackson.databind.json.JsonMapper;

@Testcontainers(disabledWithoutDocker = true)
@Import(TestcontainersConfiguration.class)
@SpringBootTest
@AutoConfigureMockMvc
class InternalRecipeApiTests {

	private static final String SOURCE = "10000recipe";

	private static final String URI = "/internal/v1/sources/10000recipe/recipes/1234567";

	// 웹 페이지에서 가져온 글에 섞이는, 줄바꿈 없는 공백(&nbsp;)
	private static final String NBSP = "\u00A0";

	private static final Instant NOW = Instant.parse("2026-12-13T01:02:03.456789Z");

	@Autowired
	MockMvcTester mvc;

	@Autowired
	InternalApiProperties internalApi;

	@Autowired
	JdbcTemplate jdbc;

	@Autowired
	RecipeService recipeService;

	@Autowired
	RecipeRepository recipeRepository;

	@Autowired
	IngredientService ingredientService;

	@Autowired
	PlatformTransactionManager transactionManager;

	@Autowired
	JsonMapper jsonMapper;

	long garlic;

	long pepper;

	@BeforeEach
	void 재료_둘만_든_사전으로_시작한다() {
		레시피와_사전을_비운다();
		garlic = ingredientService.create(new CreateIngredientRequest("마늘", null, List.of())).id();
		pepper = ingredientService.create(new CreateIngredientRequest("후추", null, List.of())).id();
	}

	// 끝난 뒤에도 비운다 — 재료를 가리키는 레시피가 남으면 같은 DB를 쓰는 재료 테스트가 재료를 지우지 못한다
	@AfterEach
	void 레시피와_사전을_비운다() {
		for (String table : List.of("recipe_step", "recipe_ingredient", "recipe", "ingredient_allergen",
				"ingredient_name", "ingredient")) {
			jdbc.update("delete from " + table);
		}
	}

	@Test
	void 처음_보내면_201과_레시피_id를_돌려주고_재료_줄과_단계를_보낸_순서대로_저장한다() {
		MvcTestResult result = put(URI, """
				{
				  "name": "김치찌개",
				  "servings": 2,
				  "cookMinutes": 30,
				  "sourceUrl": "https://www.10000recipe.com/recipe/1234567",
				  "ingredients": [
				    {"ingredientId": %d, "name": "다진 마늘", "amount": "1큰술"},
				    {"ingredientId": %d, "name": "후추", "amount": null},
				    {"ingredientId": %d, "name": "통마늘", "amount": "1쪽"}
				  ],
				  "steps": ["볶는다.", "물을 붓고 15분 끓인다."]
				}
				""".formatted(garlic, pepper, garlic)).exchange();

		assertThat(result).hasStatus(HttpStatus.CREATED)
			.bodyJson()
			.isStrictlyEqualTo("{\"id\": %d}".formatted(onlyRecipeId()));
		assertThat(jdbc.queryForMap("select source, source_recipe_id, source_url, name, servings, cook_minutes from recipe"))
			.isEqualTo(Map.of("source", SOURCE, "source_recipe_id", "1234567", "source_url",
					"https://www.10000recipe.com/recipe/1234567", "name", "김치찌개", "servings", 2, "cook_minutes", 30));
		assertThat(ingredientLines()).containsExactly(new RecipeIngredient(garlic, "다진 마늘", "1큰술"),
				new RecipeIngredient(pepper, "후추", null), new RecipeIngredient(garlic, "통마늘", "1쪽"));
		assertThat(steps()).containsExactly("볶는다.", "물을 붓고 15분 끓인다.");
	}

	@Test
	void 인분과_조리_시간은_빼도_된다() {
		assertThat(put(URI, body(Map.of()))).hasStatus(HttpStatus.CREATED);

		assertThat(jdbc.queryForMap("select servings, cook_minutes from recipe").values()).containsOnlyNulls();
	}

	@Test
	void 같은_출처로_다시_보내면_200과_같은_id를_돌려주고_내용을_모두_바꾼다() {
		assertThat(put(URI, body(Map.of("servings", 2, "cookMinutes", 30, "steps", List.of("씻는다.", "썬다.", "볶는다.")))))
			.hasStatus(HttpStatus.CREATED);
		long id = onlyRecipeId();

		assertThat(put(URI, """
				{
				  "name": "볶음밥",
				  "sourceUrl": "https://example.com/new",
				  "ingredients": [
				    {"ingredientId": %d, "name": "후추"},
				    {"ingredientId": %d, "name": "마늘"},
				    {"ingredientId": %d, "name": "후추", "amount": "조금 더"}
				  ],
				  "steps": ["볶는다."]
				}
				""".formatted(pepper, garlic, pepper)))
			.hasStatusOk()
			.bodyJson()
			.isStrictlyEqualTo("{\"id\": %d}".formatted(id));

		assertThat(onlyRecipeId()).isEqualTo(id);
		Map<String, Object> recipe = jdbc.queryForMap("select name, source_url, servings, cook_minutes from recipe");
		assertThat(recipe).containsEntry("name", "볶음밥")
			.containsEntry("source_url", "https://example.com/new")
			.containsEntry("servings", null)
			.containsEntry("cook_minutes", null);
		assertThat(ingredientLines()).containsExactly(new RecipeIngredient(pepper, "후추", null),
				new RecipeIngredient(garlic, "마늘", null), new RecipeIngredient(pepper, "후추", "조금 더"));
		assertThat(steps()).containsExactly("볶는다.");
	}

	@Test
	void 같은_요청을_두_번_보내도_레시피와_재료_줄과_단계가_늘지_않는다() {
		String body = body(Map.of());

		assertThat(put(URI, body)).hasStatus(HttpStatus.CREATED);
		assertThat(put(URI, body)).hasStatusOk();

		assertThat(count("recipe")).isEqualTo(1);
		assertThat(count("recipe_ingredient")).isEqualTo(1);
		assertThat(count("recipe_step")).isEqualTo(1);
	}

	@Test
	void 출처_사이트나_레시피_번호가_다르면_다른_레시피로_만든다() {
		for (String uri : List.of(URI, "/internal/v1/sources/10000recipe/recipes/7654321",
				"/internal/v1/sources/other/recipes/1234567")) {
			assertThat(put(uri, body(Map.of()))).hasStatus(HttpStatus.CREATED);
		}

		assertThat(count("recipe")).isEqualTo(3);
	}

	static List<Arguments> 받지_않는_값() {
		return List.of(Arguments.of(with("name", " "), "요리 이름을 적어 주세요."),
				Arguments.of(with("name", NBSP), "요리 이름을 적어 주세요."),
				Arguments.of(with("name", "김치찌개\uD83D"), "요리 이름에 깨진 글자가 있습니다."),
				Arguments.of(with("name", null), "요리 이름을 적어 주세요."),
				Arguments.of(with("name", "가".repeat(101)), "요리 이름은 100자 이하로 적어 주세요."),
				Arguments.of(with("servings", 0), "인분은 1 이상으로 적어 주세요."),
				Arguments.of(with("cookMinutes", -1), "조리 시간은 1분 이상으로 적어 주세요."),
				Arguments.of(with("sourceUrl", null), "출처 주소를 적어 주세요."),
				Arguments.of(with("sourceUrl", ""), "출처 주소를 적어 주세요."),
				Arguments.of(with("sourceUrl", NBSP), "출처 주소를 적어 주세요."),
				Arguments.of(with("sourceUrl", "javascript:alert(1)"), "출처 주소는 http나 https 주소로 적어 주세요."),
				Arguments.of(with("sourceUrl", "https://example.com/" + NBSP + "1"), "출처 주소는 http나 https 주소로 적어 주세요."),
				Arguments.of(with("sourceUrl", "https://"), "출처 주소는 http나 https 주소로 적어 주세요."),
				Arguments.of(with("sourceUrl", "https://:80"), "출처 주소는 http나 https 주소로 적어 주세요."),
				Arguments.of(with("sourceUrl", "https://example.com/" + "a".repeat(981)), "출처 주소는 1000자 이하로 적어 주세요."),
				Arguments.of(with("ingredients", null), "재료를 한 줄 이상 적어 주세요."),
				Arguments.of(with("ingredients", List.of()), "재료를 한 줄 이상 적어 주세요."),
				Arguments.of(with("ingredients", Arrays.asList((Object) null)), "재료 목록에 빈 값이 있습니다."),
				Arguments.of(with("ingredients", Collections.nCopies(101, Map.of("ingredientId", 1, "name", "물"))),
						"재료는 100줄까지 보낼 수 있습니다."),
				Arguments.of(withLine("ingredientId", null), "재료마다 재료 표준 사전의 재료 id를 적어 주세요."),
				Arguments.of(withLine("name", ""), "재료마다 화면에 보일 이름을 적어 주세요."),
				Arguments.of(withLine("name", NBSP), "재료마다 화면에 보일 이름을 적어 주세요."),
				Arguments.of(withLine("name", "마늘\uD83D"), "화면에 보일 재료 이름에 깨진 글자가 있습니다."),
				Arguments.of(withLine("name", "가".repeat(101)), "화면에 보일 재료 이름은 100자 이하로 적어 주세요."),
				Arguments.of(withLine("amount", "가".repeat(101)), "재료의 양은 100자 이하로 적어 주세요."),
				Arguments.of(withLine("amount", "1큰술\uD83D"), "재료의 양에 깨진 글자가 있습니다."),
				Arguments.of(with("steps", null), "조리 단계를 하나 이상 적어 주세요."),
				Arguments.of(with("steps", List.of()), "조리 단계를 하나 이상 적어 주세요."),
				Arguments.of(with("steps", List.of("볶는다.", " ")), "조리 단계에 빈 값이 있습니다."),
				Arguments.of(with("steps", Arrays.asList("볶는다.", null)), "조리 단계에 빈 값이 있습니다."),
				Arguments.of(with("steps", List.of(NBSP)), "조리 단계에 빈 값이 있습니다."),
				Arguments.of(with("steps", List.of("볶는다.\uD83D")), "조리 단계에 깨진 글자가 있습니다."),
				Arguments.of(with("steps", Collections.nCopies(101, "볶는다.")), "조리 단계는 100개까지 보낼 수 있습니다."),
				Arguments.of(with("steps", List.of("가".repeat(1001))), "조리 단계는 하나에 1000자 이하로 적어 주세요."));
	}

	@ParameterizedTest(name = "{index}: {1}")
	@MethodSource("받지_않는_값")
	void 받지_않는_값이_있으면_400과_문구를_돌려주고_저장하지_않는다(Map<String, Object> changes, String message) {
		assertBadRequest(URI, body(changes), message);

		assertThat(count("recipe")).isZero();
	}

	@Test
	void 앞뒤의_보이지_않는_글자는_빼고_저장하고_공백뿐인_양은_없는_것으로_본다() {
		Map<String, Object> line = Map.of("ingredientId", garlic, "name", NBSP + "다진 마늘", "amount", NBSP);

		assertThat(put(URI,
				body(Map.of("name", "마늘볶음" + NBSP, "sourceUrl", "https://example.com/1" + NBSP + "\n", "ingredients",
						List.of(line), "steps", List.of("볶는다." + NBSP)))))
			.hasStatus(HttpStatus.CREATED);

		assertThat(jdbc.queryForObject("select name from recipe", String.class)).isEqualTo("마늘볶음");
		assertThat(jdbc.queryForObject("select source_url from recipe", String.class)).isEqualTo("https://example.com/1");
		assertThat(ingredientLines()).containsExactly(new RecipeIngredient(garlic, "다진 마늘", null));
		assertThat(steps()).containsExactly("볶는다.");
	}

	@Test
	void 출처_주소는_유니코드_조합을_바꾸지_않고_저장한다() {
		String url = "https://example.com/" + Normalizer.normalize("김치찌개", Normalizer.Form.NFD);

		assertThat(put(URI, body(Map.of("sourceUrl", url)))).hasStatus(HttpStatus.CREATED);

		assertThat(jdbc.queryForObject("select source_url from recipe", String.class)).isEqualTo(url);
	}

	@Test
	void 글자_수가_상한과_같으면_받는다() {
		// 이모지는 자바 문자열 길이로 2지만 DB에는 한 글자다
		String uri = "/internal/v1/sources/" + "s".repeat(50) + "/recipes/" + "1".repeat(100);
		Map<String, Object> line = Map.of("ingredientId", garlic, "name", "가".repeat(100), "amount", "가".repeat(100));

		assertThat(put(uri,
				body(Map.of("name", "가".repeat(100), "sourceUrl", "https://example.com/" + "a".repeat(980),
						"ingredients", List.of(line), "steps", List.of("🧄".repeat(1000))))))
			.hasStatus(HttpStatus.CREATED);
	}

	@Test
	void 주소에_든_출처_사이트와_레시피_번호가_받지_않는_값이면_400() {
		assertBadRequest("/internal/v1/sources/ /recipes/1", body(Map.of()), "출처 사이트는 영문, 숫자, 기호(. _ ~ -)로 적어 주세요.");
		assertBadRequest("/internal/v1/sources/" + "s".repeat(51) + "/recipes/1", body(Map.of()),
				"출처 사이트는 50자 이하로 적어 주세요.");
		assertBadRequest("/internal/v1/sources/" + "🧄".repeat(26) + "/recipes/1", body(Map.of()),
				"출처 사이트는 영문, 숫자, 기호(. _ ~ -)로 적어 주세요.");
		assertBadRequest("/internal/v1/sources/10000recipe/recipes/ ", body(Map.of()),
				"출처 사이트의 레시피 번호는 영문, 숫자, 기호(. _ ~ -)로 적어 주세요.");
		assertBadRequest("/internal/v1/sources/10000recipe/recipes/1234567" + NBSP, body(Map.of()),
				"출처 사이트의 레시피 번호는 영문, 숫자, 기호(. _ ~ -)로 적어 주세요.");
		assertBadRequest("/internal/v1/sources/10000recipe/recipes/" + "1".repeat(101), body(Map.of()),
				"출처 사이트의 레시피 번호는 100자 이하로 적어 주세요.");
	}

	@Test
	void 사전에_없는_재료_id가_있으면_400과_그_id를_돌려주고_있던_내용은_그대로_둔다() {
		assertThat(put(URI, body(Map.of()))).hasStatus(HttpStatus.CREATED);

		assertBadRequest(URI,
				body(Map.of("name", "바뀌면 안 되는 이름", "ingredients",
						List.of(Map.of("ingredientId", 999_999, "name", "모르는 재료"),
								Map.of("ingredientId", garlic, "name", "마늘"),
								Map.of("ingredientId", 888_888, "name", "모르는 재료"),
								Map.of("ingredientId", 999_999, "name", "모르는 재료")))),
				"재료 표준 사전에 없는 재료 id가 있습니다: 888888, 999999");

		assertThat(jdbc.queryForObject("select name from recipe", String.class)).isEqualTo("마늘볶음");
		assertThat(ingredientLines()).containsExactly(new RecipeIngredient(garlic, "다진 마늘", "1큰술"));
	}

	@Test
	void 토큰이_없거나_틀리면_401이고_저장하지_않는다() {
		assertThat(mvc.put().uri(URI).contentType(MediaType.APPLICATION_JSON).content(body(Map.of())))
			.hasStatus(HttpStatus.UNAUTHORIZED);
		assertThat(mvc.put()
			.uri(URI)
			.header("X-Internal-Token", "wrong")
			.contentType(MediaType.APPLICATION_JSON)
			.content(body(Map.of()))).hasStatus(HttpStatus.UNAUTHORIZED);

		assertThat(count("recipe")).isZero();
	}

	@Test
	void JSON을_받지_않는_요청은_저장하기_전에_406() {
		assertThat(put(URI, body(Map.of())).accept(MediaType.parseMediaType("text/csv")))
			.hasStatus(HttpStatus.NOT_ACCEPTABLE);

		assertThat(count("recipe")).isZero();
	}

	@Test
	void 출처_겹침은_DB_제약도_막고_그_오류는_409로_바뀐다() {
		recipeRepository.saveAndFlush(Recipe.create(SOURCE, "1234567", content("먼저", 1), NOW));

		// 서비스의 확인을 거치지 않고 저장한다 — 두 요청이 동시에 확인을 지난 경우와 같다
		assertThatThrownBy(() -> ConcurrentSave.duplicateToConflict("겹침",
				() -> recipeRepository
					.saveAndFlush(Recipe.create(SOURCE, "1234567", content("나중", 1), NOW))))
			.isInstanceOf(ConflictException.class);
	}

	@Test
	void 같은_레시피를_바꾸는_요청이_겹치면_앞_요청이_끝난_뒤에_바꿔_내용이_섞이지_않는다() throws Exception {
		recipeService.register(SOURCE, "1234567", content("처음", 2));

		CompletableFuture<RegisteredRecipe> later = serviceTransaction().execute(status -> {
			recipeService.register(SOURCE, "1234567", content("먼저", 5));
			CompletableFuture<RegisteredRecipe> waiting = CompletableFuture
				.supplyAsync(() -> recipeService.register(SOURCE, "1234567", content("나중", 3)));
			assertThatThrownBy(() -> waiting.get(1, TimeUnit.SECONDS)).isInstanceOf(TimeoutException.class);
			return waiting;
		});

		assertThat(later.get(10, TimeUnit.SECONDS).created()).isFalse();
		assertThat(jdbc.queryForObject("select name from recipe", String.class)).isEqualTo("나중");
		assertThat(ingredientLines()).extracting(RecipeIngredient::name).containsExactly("나중 0", "나중 1", "나중 2");
		assertThat(steps()).containsExactly("나중 0", "나중 1", "나중 2");
	}

	@Test
	void 서로_다른_레시피를_처음_넣는_요청은_서로_기다리지_않는다() {
		serviceTransaction().executeWithoutResult(status -> {
			recipeService.register(SOURCE, "1", content("먼저", 1));
			assertThat(CompletableFuture.supplyAsync(() -> recipeService.register(SOURCE, "2", content("나중", 1))))
				.succeedsWithin(10, TimeUnit.SECONDS)
				.extracting(RegisteredRecipe::created)
				.isEqualTo(true);
		});

		assertThat(count("recipe")).isEqualTo(2);
	}

	@Test
	void 재료_행_잠금을_기다리다_시간을_넘기면_409로_바꾸지_않는다() {
		serviceTransaction().executeWithoutResult(status -> {
			jdbc.queryForList("select id from ingredient where id = ? for update", garlic);
			assertThat(CompletableFuture.supplyAsync(() -> catchThrowable(() -> registerWaitingOneSecondForLocks())))
				.succeedsWithin(10, TimeUnit.SECONDS)
				.isInstanceOf(CannotAcquireLockException.class);
		});

		assertThat(count("recipe")).isZero();
	}

	@Test
	void 시각은_서버_시간대와_상관없이_UTC로_저장한다() {
		recipeRepository
			.saveAndFlush(Recipe.create(SOURCE, "1", content("시각", 1), NOW));

		assertThat(jdbc.queryForMap("select cast(created_at as char) as created, cast(updated_at as char) as updated from recipe")
			.values()).containsOnly("2026-12-13 01:02:03.456789");
		assertThat(recipeRepository.findAll()).singleElement()
			.extracting(Recipe::getCreatedAt)
			.isEqualTo(NOW);
	}

	// register()를 감싸 커밋을 늦추는 트랜잭션. 안쪽 격리 수준은 바깥을 따르므로 register()와 같게 둔다
	private TransactionTemplate serviceTransaction() {
		TransactionTemplate transaction = new TransactionTemplate(transactionManager);
		transaction.setIsolationLevel(TransactionDefinition.ISOLATION_READ_COMMITTED);
		return transaction;
	}

	// 같은 연결을 다른 테스트가 다시 쓰므로 줄인 잠금 대기 시간을 끝나면 되돌린다
	private void registerWaitingOneSecondForLocks() {
		serviceTransaction().executeWithoutResult(status -> {
			jdbc.execute("set session innodb_lock_wait_timeout = 1");
			try {
				recipeService.register(SOURCE, "1", content("나중", 1));
			}
			finally {
				jdbc.execute("set session innodb_lock_wait_timeout = default");
			}
		});
	}

	private RecipeContent content(String prefix, int lines) {
		List<String> texts = IntStream.range(0, lines).mapToObj(i -> prefix + " " + i).toList();
		return new RecipeContent(prefix, null, null, "https://example.com/1",
				texts.stream().map(text -> new RecipeIngredient(garlic, text, null)).toList(), texts);
	}

	private static Map<String, Object> with(String field, Object value) {
		Map<String, Object> changes = new HashMap<>();
		changes.put(field, value);
		return changes;
	}

	private static Map<String, Object> withLine(String field, Object value) {
		return with("line." + field, value);
	}

	// 맞는 요청에서 몇 칸만 바꾼 본문. "line.이름"은 첫 재료 줄의 칸을 바꾼다
	private String body(Map<String, Object> changes) {
		Map<String, Object> line = new HashMap<>(Map.of("ingredientId", garlic, "name", "다진 마늘", "amount", "1큰술"));
		Map<String, Object> recipe = new HashMap<>(Map.of("name", "마늘볶음", "sourceUrl", "https://example.com/1",
				"ingredients", List.of(line), "steps", List.of("볶는다.")));
		changes.forEach((field, value) -> {
			if (field.startsWith("line.")) {
				line.put(field.substring("line.".length()), value);
			}
			else {
				recipe.put(field, value);
			}
		});
		// 깨진 글자(짝 없는 서러게이트)는 UTF-8 본문에 그대로 쓸 수 없어 JSON 이스케이프로 보낸다
		return jsonMapper.writer().with(JsonWriteFeature.ESCAPE_NON_ASCII).writeValueAsString(recipe);
	}

	private void assertBadRequest(String uri, String body, String message) {
		assertThat(put(uri, body)).hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo(jsonMapper.writeValueAsString(Map.of("message", message)));
	}

	private MockMvcTester.MockMvcRequestBuilder put(String uri, String json) {
		return mvc.put()
			.uri(uri)
			.header("X-Internal-Token", internalApi.token())
			.contentType(MediaType.APPLICATION_JSON)
			.content(json);
	}

	private long onlyRecipeId() {
		return jdbc.queryForObject("select id from recipe", Long.class);
	}

	private int count(String table) {
		return jdbc.queryForObject("select count(*) from " + table, Integer.class);
	}

	private List<RecipeIngredient> ingredientLines() {
		return jdbc.query("select ingredient_id, name, amount from recipe_ingredient order by recipe_id, position",
				(row, number) -> new RecipeIngredient(row.getLong("ingredient_id"), row.getString("name"),
						row.getString("amount")));
	}

	private List<String> steps() {
		return jdbc.queryForList("select description from recipe_step order by recipe_id, position", String.class);
	}

}
