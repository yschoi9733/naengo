package com.naengo.ingredient;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;
import org.testcontainers.junit.jupiter.Testcontainers;

import com.naengo.TestcontainersConfiguration;
import com.naengo.common.security.InternalApiProperties;

import tools.jackson.databind.json.JsonMapper;

@Testcontainers(disabledWithoutDocker = true)
@Import(TestcontainersConfiguration.class)
@SpringBootTest
@AutoConfigureMockMvc
class InternalIngredientApiTests {

	@Autowired
	MockMvcTester mvc;

	@Autowired
	InternalApiProperties internalApi;

	@Autowired
	JdbcTemplate jdbc;

	@Autowired
	IngredientRepository ingredientRepository;

	@Autowired
	JsonMapper jsonMapper;

	@BeforeEach
	void 사전을_비운다() {
		jdbc.update("delete from ingredient_allergen");
		jdbc.update("delete from ingredient_name");
		jdbc.update("delete from ingredient");
	}

	@Test
	void 재료를_만들면_201과_만든_재료를_돌려주고_목록에_다른_이름과_알레르기_코드가_함께_나온다() {
		IngredientResponse created = create("""
				{"name": "양조간장", "aliases": ["진간장", "간장"], "allergens": ["WHEAT", "SOYBEAN"]}
				""");

		assertThat(created.id()).isNotNull();
		assertThat(created).isEqualTo(new IngredientResponse(created.id(), "양조간장", List.of("간장", "진간장"),
				List.of(Allergen.SOYBEAN, Allergen.WHEAT)));
		assertThat(list()).containsExactly(created);
	}

	@Test
	void 다른_이름은_빼도_되고_알레르기_코드가_빈_목록이면_표시_대상이_없는_재료로_만든다() {
		IngredientResponse created = create("""
				{"name": "물", "allergens": []}
				""");

		assertThat(created.aliases()).isEmpty();
		assertThat(created.allergens()).isEmpty();
	}

	@Test
	void 알레르기_코드_칸이_없으면_400() {
		assertThat(post("/internal/v1/ingredients", """
				{"name": "대파"}
				"""))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "알레르기 코드 목록을 보내 주세요. 해당하는 것이 없으면 빈 목록을 보냅니다."}
					""");
		assertThat(list()).isEmpty();
	}

	@Test
	void 없는_알레르기_코드가_있으면_400() {
		assertThat(post("/internal/v1/ingredients", """
				{"name": "참기름", "allergens": ["SESAME"]}
				"""))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "요청 본문을 읽을 수 없습니다. JSON 형식과 값을 확인해 주세요."}
					""");
	}

	@Test
	void 이름이_50자를_넘으면_400() {
		assertThat(post("/internal/v1/ingredients", "{\"name\": \"" + "가".repeat(51) + "\", \"allergens\": []}"))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "재료 이름은 50자 이하로 적어 주세요."}
					""");
	}

	@Test
	void 이름에_짝_없는_서러게이트가_있으면_400() {
		// JSON 이스케이프로 온 깨진 글자. Jackson은 짝을 따지지 않고 받는다
		assertThat(post("/internal/v1/ingredients", "{\"name\": \"대\\uD800파\", \"allergens\": []}"))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "재료 이름에 깨진 글자가 있습니다."}
					""");
		assertThat(list()).isEmpty();
	}

	@Test
	void 한_요청_안에서_이름이_겹치면_400() {
		assertThat(post("/internal/v1/ingredients", """
				{"name": "대파", "aliases": ["파", "대파"], "allergens": []}
				"""))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "요청 안에 같은 이름이 두 번 들어 있습니다: 대파"}
					""");
	}

	@Test
	void 표준_이름이든_다른_이름이든_다른_재료에_쓰인_이름이면_409() {
		create("""
				{"name": "대파", "aliases": ["파"], "allergens": []}
				""");

		// 다른 재료의 표준 이름, 다른 이름과 겹치는 표준 이름, 다른 재료의 표준 이름과 겹치는 다른 이름
		for (String body : List.of("""
				{"name": "대파", "allergens": []}
				""", """
				{"name": "파", "allergens": []}
				""", """
				{"name": "쪽파", "aliases": ["대파"], "allergens": []}
				""")) {
			assertThat(post("/internal/v1/ingredients", body)).hasStatus(HttpStatus.CONFLICT)
				.bodyJson()
				.extractingPath("$.message")
				.asString()
				.startsWith("이미 쓰인 이름입니다: ");
		}
		assertThat(list()).hasSize(1);
	}

	@Test
	void JSON을_받지_않는_요청은_저장하기_전에_406() {
		assertThat(post("/internal/v1/ingredients", """
				{"name": "대파", "allergens": []}
				""").accept(MediaType.parseMediaType("text/csv"))).hasStatus(HttpStatus.NOT_ACCEPTABLE);
		assertThat(list()).isEmpty();
	}

	@Test
	void 다른_이름이_100개를_넘으면_400() {
		List<String> aliases = new ArrayList<>();
		for (int i = 0; i < 101; i++) {
			aliases.add("파" + i);
		}

		assertThat(post("/internal/v1/ingredients",
				jsonMapper.writeValueAsString(Map.of("name", "대파", "aliases", aliases, "allergens", List.of()))))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "다른 이름은 한 번에 100개까지 보낼 수 있습니다."}
					""");
	}

	@Test
	void 다른_이름을_더하면_201과_고친_재료를_돌려준다() {
		IngredientResponse created = create("""
				{"name": "대파", "aliases": ["파"], "allergens": []}
				""");

		assertThat(post("/internal/v1/ingredients/" + created.id() + "/aliases", """
				{"name": "굵은파"}
				"""))
			.hasStatus(HttpStatus.CREATED)
			.bodyJson()
			.convertTo(IngredientResponse.class)
			.isEqualTo(new IngredientResponse(created.id(), "대파", List.of("굵은파", "파"), List.of()));
		assertThat(list()).singleElement().extracting(IngredientResponse::aliases).isEqualTo(List.of("굵은파", "파"));
	}

	@Test
	void 더할_다른_이름이_이미_쓰였으면_409() {
		IngredientResponse leek = create("""
				{"name": "대파", "aliases": ["파"], "allergens": []}
				""");
		create("""
				{"name": "쪽파", "allergens": []}
				""");

		for (String name : List.of("대파", "파", "쪽파")) {
			assertThat(post("/internal/v1/ingredients/" + leek.id() + "/aliases", "{\"name\": \"" + name + "\"}"))
				.hasStatus(HttpStatus.CONFLICT)
				.bodyJson()
				.isStrictlyEqualTo("{\"message\": \"이미 쓰인 이름입니다: " + name + "\"}");
		}
	}

	@Test
	void 없는_재료에_다른_이름을_더하면_404() {
		assertThat(post("/internal/v1/ingredients/999999/aliases", """
				{"name": "파"}
				"""))
			.hasStatus(HttpStatus.NOT_FOUND)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "재료를 찾을 수 없습니다."}
					""");
	}

	@Test
	void 이름_겹침은_DB_제약도_막고_서비스가_409로_바꿀_수_있는_UNIQUE_위반으로_난다() {
		ingredientRepository.saveAndFlush(Ingredient.create("대파", List.of("파"), List.of()));

		// 서비스의 이름 확인을 거치지 않고 저장한다 — 두 요청이 동시에 확인을 지난 경우와 같다
		for (Ingredient duplicate : List.of(Ingredient.create("대파", List.of(), List.of()),
				Ingredient.create("쪽파", List.of("대파"), List.of()), Ingredient.create("파", List.of(), List.of()))) {
			assertThatThrownBy(() -> ingredientRepository.saveAndFlush(duplicate))
				.isInstanceOfSatisfying(DataIntegrityViolationException.class,
						ex -> assertThat(IngredientService.isUniqueViolation(ex)).isTrue());
		}
	}

	private IngredientResponse create(String json) {
		MvcTestResult result = post("/internal/v1/ingredients", json).exchange();
		assertThat(result).hasStatus(HttpStatus.CREATED);
		return assertThat(result).bodyJson().convertTo(IngredientResponse.class).actual();
	}

	private List<IngredientResponse> list() {
		MvcTestResult result = mvc.get()
			.uri("/internal/v1/ingredients")
			.header("X-Internal-Token", internalApi.token())
			.exchange();
		assertThat(result).hasStatusOk();
		return List.of(assertThat(result).bodyJson().convertTo(IngredientResponse[].class).actual());
	}

	private MockMvcTester.MockMvcRequestBuilder post(String uri, String json) {
		return mvc.post()
			.uri(uri)
			.header("X-Internal-Token", internalApi.token())
			.contentType(MediaType.APPLICATION_JSON)
			.content(json);
	}

}
