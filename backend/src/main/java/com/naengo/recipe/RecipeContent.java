package com.naengo.recipe;

import java.util.List;

/**
 * 레시피를 다시 등록할 때 통째로 바뀌는 내용. servings와 cookMinutes는 없으면 null이다.
 */
public record RecipeContent(String name, Integer servings, Integer cookMinutes, String sourceUrl,
		List<RecipeIngredient> ingredients, List<String> steps) {

	public RecipeContent {
		ingredients = List.copyOf(ingredients);
		steps = List.copyOf(steps);
	}

}
