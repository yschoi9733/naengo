package com.naengo.recipe;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Pattern;

import org.hibernate.validator.constraints.CodePointLength;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import lombok.RequiredArgsConstructor;

/**
 * AI 서버가 검수를 마친 레시피를 넣을 때 부르는 내부 API. 출처로 레시피를 가리키므로 같은 레시피를 다시 보내도 둘로 늘지 않는다.
 * produces를 거는 이유는 InternalIngredientController와 같다.
 */
@RestController
@RequestMapping(path = "/internal/v1/sources/{source}/recipes", produces = MediaType.APPLICATION_JSON_VALUE)
@RequiredArgsConstructor
class InternalRecipeController {

	// 주소에 바꾸지 않고 쓸 수 있는 글자만 받는다. 보이지 않는 글자나 유니코드 조합만 다른 값이 다른 레시피가 되는 일도 막는다
	private static final String URL_SAFE = "[A-Za-z0-9._~-]+";

	private final RecipeService recipeService;

	@PutMapping("/{sourceRecipeId}")
	ResponseEntity<RecipeIdResponse> register(
			@PathVariable @Pattern(regexp = URL_SAFE, message = "출처 사이트는 영문, 숫자, 기호(. _ ~ -)로 적어 주세요.")
			@CodePointLength(max = Recipe.MAX_SOURCE_LENGTH, message = "출처 사이트는 {max}자 이하로 적어 주세요.") String source,
			@PathVariable
			@Pattern(regexp = URL_SAFE, message = "출처 사이트의 레시피 번호는 영문, 숫자, 기호(. _ ~ -)로 적어 주세요.")
			@CodePointLength(max = Recipe.MAX_SOURCE_RECIPE_ID_LENGTH,
					message = "출처 사이트의 레시피 번호는 {max}자 이하로 적어 주세요.") String sourceRecipeId,
			@Valid @RequestBody RegisterRecipeRequest request) {
		RegisteredRecipe registered = recipeService.register(source, sourceRecipeId, request.toContent());
		return ResponseEntity.status(registered.created() ? HttpStatus.CREATED : HttpStatus.OK)
			.body(new RecipeIdResponse(registered.id()));
	}

}
