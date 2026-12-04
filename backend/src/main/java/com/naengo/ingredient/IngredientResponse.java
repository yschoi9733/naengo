package com.naengo.ingredient;

import java.util.List;

public record IngredientResponse(Long id, String name, List<String> aliases, List<Allergen> allergens) {

	static IngredientResponse from(Ingredient ingredient) {
		return new IngredientResponse(ingredient.getId(), ingredient.getName(), ingredient.getAliases(),
				ingredient.getAllergens());
	}

}
