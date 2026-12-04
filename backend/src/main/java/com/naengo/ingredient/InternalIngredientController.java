package com.naengo.ingredient;

import java.util.List;

import jakarta.validation.Valid;

import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import lombok.RequiredArgsConstructor;

/**
 * AI 서버가 부르는 내부 API. 수집한 레시피의 재료 이름을 맞출 때 목록을 받고, 검수하며 재료와 다른 이름을 넣는다.
 * produces를 걸어 JSON을 받지 않는 요청은 처리하기 전에 406으로 막는다 — 걸지 않으면 재료를 저장한 뒤 응답을 쓰다가 406이 난다.
 */
@RestController
@RequestMapping(path = "/internal/v1/ingredients", produces = MediaType.APPLICATION_JSON_VALUE)
@RequiredArgsConstructor
class InternalIngredientController {

	private final IngredientService ingredientService;

	// 재료가 수천 개를 넘기 전까지는 나눠 받기(페이지)를 두지 않는다
	@GetMapping
	List<IngredientResponse> findAll() {
		return ingredientService.findAll();
	}

	@PostMapping
	@ResponseStatus(HttpStatus.CREATED)
	IngredientResponse create(@Valid @RequestBody CreateIngredientRequest request) {
		return ingredientService.create(request);
	}

	@PostMapping("/{ingredientId}/aliases")
	@ResponseStatus(HttpStatus.CREATED)
	IngredientResponse addAlias(@PathVariable long ingredientId, @Valid @RequestBody AddAliasRequest request) {
		return ingredientService.addAlias(ingredientId, request);
	}

}
