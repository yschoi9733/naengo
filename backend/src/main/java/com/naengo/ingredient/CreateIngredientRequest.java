package com.naengo.ingredient;

import java.util.List;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

/**
 * 다른 이름 목록(aliases)은 빼도 된다. 알레르기 코드 목록(allergens)은 꼭 보내고, 해당하는 것이 없으면 빈 목록을 보낸다. 이름 길이는
 * 앞뒤 공백을 빼고 맞춘 뒤에 재야 해서 Ingredient가 확인한다.
 */
public record CreateIngredientRequest(
		@NotBlank(message = "재료의 표준 이름을 적어 주세요.") String name,

		@Size(max = 100, message = "다른 이름은 한 번에 {max}개까지 보낼 수 있습니다.")
		List<@NotBlank(message = "다른 이름에 빈 값이 있습니다.") String> aliases,

		@NotNull(message = "알레르기 코드 목록을 보내 주세요. 해당하는 것이 없으면 빈 목록을 보냅니다.")
		List<@NotNull(message = "알레르기 코드 목록에 빈 값이 있습니다.") Allergen> allergens) {

	public CreateIngredientRequest {
		aliases = aliases == null ? List.of() : aliases;
	}

}
