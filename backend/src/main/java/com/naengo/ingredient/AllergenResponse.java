package com.naengo.ingredient;

public record AllergenResponse(String code, String name) {

	static AllergenResponse from(Allergen allergen) {
		return new AllergenResponse(allergen.name(), allergen.getKoreanName());
	}

}
