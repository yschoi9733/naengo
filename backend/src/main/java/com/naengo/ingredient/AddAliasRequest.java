package com.naengo.ingredient;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record AddAliasRequest(
		@NotBlank(message = "더할 다른 이름을 적어 주세요.")
		@Size(max = Ingredient.MAX_NAME_LENGTH, message = "재료 이름은 {max}자 이하로 적어 주세요.")
		String name) {
}
