package com.naengo.recipe;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Instant;
import java.util.List;

import org.junit.jupiter.api.Test;

class RecipeTests {

	private static final Instant CREATED = Instant.parse("2026-12-13T00:00:00Z");

	private static final Instant REPLACED = Instant.parse("2026-12-14T00:00:00Z");

	@Test
	void 처음_만들면_만든_시각과_바뀐_시각이_같다() {
		Recipe recipe = Recipe.create("10000recipe", "1", kimchiStew(), CREATED);

		assertThat(recipe.getCreatedAt()).isEqualTo(CREATED);
		assertThat(recipe.getUpdatedAt()).isEqualTo(CREATED);
	}

	@Test
	void 내용을_바꾸면_출처와_만든_시각만_남고_나머지는_통째로_바뀐다() {
		Recipe recipe = Recipe.create("10000recipe", "1", kimchiStew(), CREATED);
		RecipeContent content = new RecipeContent("김치볶음밥", null, null, "https://example.com/2",
				List.of(new RecipeIngredient(3L, "밥", "1공기")), List.of("볶는다."));

		recipe.replaceContent(content, REPLACED);

		assertThat(recipe.getSource()).isEqualTo("10000recipe");
		assertThat(recipe.getSourceRecipeId()).isEqualTo("1");
		assertThat(recipe.getCreatedAt()).isEqualTo(CREATED);
		assertThat(recipe.getUpdatedAt()).isEqualTo(REPLACED);
		assertThat(new RecipeContent(recipe.getName(), recipe.getServings(), recipe.getCookMinutes(),
				recipe.getSourceUrl(), recipe.getIngredients(), recipe.getSteps()))
			.isEqualTo(content);
	}

	@Test
	void 내용이_그대로면_바뀐_시각도_그대로_둔다() {
		Recipe recipe = Recipe.create("10000recipe", "1", kimchiStew(), CREATED);

		recipe.replaceContent(kimchiStew(), REPLACED);

		assertThat(recipe.getUpdatedAt()).isEqualTo(CREATED);
	}

	@Test
	void 지금_재료_줄과_단계를_그대로_넘겨도_사라지지_않는다() {
		Recipe recipe = Recipe.create("10000recipe", "1", kimchiStew(), CREATED);

		recipe.replaceContent(new RecipeContent("돼지고기 김치찌개", 2, 30, "https://example.com/1", recipe.getIngredients(),
				recipe.getSteps()), REPLACED);

		assertThat(recipe.getIngredients()).isEqualTo(kimchiStew().ingredients());
		assertThat(recipe.getSteps()).isEqualTo(kimchiStew().steps());
	}

	private static RecipeContent kimchiStew() {
		return new RecipeContent("김치찌개", 2, 30, "https://example.com/1",
				List.of(new RecipeIngredient(1L, "김치", "1/4포기"), new RecipeIngredient(2L, "물", null)),
				List.of("김치를 볶는다.", "물을 붓고 끓인다."));
	}

}
