package com.naengo.recipe;

import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;

/**
 * 레시피의 재료 줄. name은 화면에 보일 이름("다진 마늘")이고, 알레르기는 ingredientId가 가리키는 재료 표준 사전의 재료로 거른다.
 */
@Embeddable
public record RecipeIngredient(
		@Column(nullable = false) Long ingredientId,

		@Column(nullable = false, length = MAX_NAME_LENGTH) String name,

		@Column(length = MAX_AMOUNT_LENGTH) String amount) {

	static final int MAX_NAME_LENGTH = 100;

	static final int MAX_AMOUNT_LENGTH = 100;

}
