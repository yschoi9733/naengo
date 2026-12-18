package com.naengo.recipe;

import java.util.List;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

import org.hibernate.validator.constraints.CodePointLength;

import com.naengo.common.text.CleanText;

/**
 * 인분(servings), 조리 시간(cookMinutes), 재료 줄의 양(amount)은 없으면 빼거나 null로 보낸다. 글자 수는 DB(VARCHAR)처럼
 * 코드 포인트로 센다(@CodePointLength).
 */
public record RegisterRecipeRequest(
		@NotBlank(message = "요리 이름을 적어 주세요.")
		@CodePointLength(max = Recipe.MAX_NAME_LENGTH, message = "요리 이름은 {max}자 이하로 적어 주세요.")
		@Pattern(regexp = CleanText.NO_BROKEN_CHARACTER, message = "요리 이름에 깨진 글자가 있습니다.") String name,

		@Positive(message = "인분은 1 이상으로 적어 주세요.") Integer servings,

		@Positive(message = "조리 시간은 1분 이상으로 적어 주세요.") Integer cookMinutes,

		@NotNull(message = "출처 주소를 적어 주세요.")
		@CodePointLength(max = Recipe.MAX_SOURCE_URL_LENGTH, message = "출처 주소는 {max}자 이하로 적어 주세요.")
		@Pattern(regexp = "https?://[\\p{L}\\p{N}][^\\s\\p{Z}\\p{C}]*", flags = Pattern.Flag.CASE_INSENSITIVE,
				message = "출처 주소는 http나 https 주소로 적어 주세요.") String sourceUrl,

		@NotEmpty(message = "재료를 한 줄 이상 적어 주세요.")
		@Size(max = 100, message = "재료는 {max}줄까지 보낼 수 있습니다.")
		List<@NotNull(message = "재료 목록에 빈 값이 있습니다.") @Valid IngredientLine> ingredients,

		@NotEmpty(message = "조리 단계를 하나 이상 적어 주세요.")
		@Size(max = 100, message = "조리 단계는 {max}개까지 보낼 수 있습니다.")
		List<@NotBlank(message = "조리 단계에 빈 값이 있습니다.")
		@CodePointLength(max = Recipe.MAX_STEP_LENGTH, message = "조리 단계는 하나에 {max}자 이하로 적어 주세요.")
		@Pattern(regexp = CleanText.NO_BROKEN_CHARACTER, message = "조리 단계에 깨진 글자가 있습니다.") String> steps) {

	public RegisterRecipeRequest {
		name = CleanText.of(name);
		// 빈 주소도 없는 주소로 보고 '적어 주세요' 문구를 돌려준다
		String cleanUrl = CleanText.strip(sourceUrl);
		sourceUrl = "".equals(cleanUrl) ? null : cleanUrl;
		steps = steps == null ? null : steps.stream().map(CleanText::of).toList();
	}

	public record IngredientLine(
			@NotNull(message = "재료마다 재료 표준 사전의 재료 id를 적어 주세요.") Long ingredientId,

			@NotBlank(message = "재료마다 화면에 보일 이름을 적어 주세요.")
			@CodePointLength(max = RecipeIngredient.MAX_NAME_LENGTH, message = "화면에 보일 재료 이름은 {max}자 이하로 적어 주세요.")
			@Pattern(regexp = CleanText.NO_BROKEN_CHARACTER, message = "화면에 보일 재료 이름에 깨진 글자가 있습니다.") String name,

			@CodePointLength(max = RecipeIngredient.MAX_AMOUNT_LENGTH, message = "재료의 양은 {max}자 이하로 적어 주세요.")
			@Pattern(regexp = CleanText.NO_BROKEN_CHARACTER, message = "재료의 양에 깨진 글자가 있습니다.") String amount) {

		public IngredientLine {
			name = CleanText.of(name);
			// 다시 보낸 요청에서 ""와 null이 다른 내용으로 보이지 않게, 양이 없다는 표시를 null 하나로 맞춘다
			String cleanAmount = CleanText.of(amount);
			amount = "".equals(cleanAmount) ? null : cleanAmount;
		}

	}

	RecipeContent toContent() {
		return new RecipeContent(name, servings, cookMinutes, sourceUrl,
				ingredients.stream()
					.map(line -> new RecipeIngredient(line.ingredientId(), line.name(), line.amount()))
					.toList(),
				steps);
	}

}
