package com.naengo.ingredient;

import java.util.List;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

/**
 * 다른 이름 목록(aliases)은 빼도 된다. 알레르기 코드 목록(allergens)은 꼭 보내고, 해당하는 것이 없으면 빈 목록을 보낸다.
 */
public record CreateIngredientRequest(
		@NotBlank(message = "재료의 표준 이름을 적어 주세요.")
		@Size(max = Ingredient.MAX_NAME_LENGTH, message = "재료 이름은 {max}자 이하로 적어 주세요.")
		String name,

		List<@NotBlank(message = "다른 이름에 빈 값이 있습니다.")
		@Size(max = Ingredient.MAX_NAME_LENGTH, message = "재료 이름은 {max}자 이하로 적어 주세요.") String> aliases,

		@NotNull(message = "알레르기 코드 목록을 보내 주세요. 해당하는 것이 없으면 빈 목록을 보냅니다.")
		List<@NotNull(message = "알레르기 코드 목록에 빈 값이 있습니다.") Allergen> allergens) {

	public CreateIngredientRequest {
		aliases = aliases == null ? List.of() : aliases;
	}

}
