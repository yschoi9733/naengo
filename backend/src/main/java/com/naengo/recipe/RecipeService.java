package com.naengo.recipe;

import java.time.Clock;
import java.util.List;
import java.util.Optional;
import java.util.stream.Collectors;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

import com.naengo.common.error.ConcurrentSave;
import com.naengo.common.error.InvalidRequestException;
import com.naengo.ingredient.IngredientService;

import lombok.RequiredArgsConstructor;

@Service
@RequiredArgsConstructor
public class RecipeService {

	private final RecipeRepository recipeRepository;

	private final IngredientService ingredientService;

	private final Clock clock;

	// 격리 수준을 MySQL 기본값(REPEATABLE_READ)이 아니라 READ_COMMITTED로 둔다. 기본값에서는 두 문제가 생긴다.
	// 1. 같은 레시피를 등록하는 요청 A와 B가 겹치면, B는 A가 끝나길 기다렸다가 읽는데도
	//    A가 저장하기 전의 재료 줄과 단계를 본다(잠그기 전에 찍힌 스냅숏).
	//    그 낡은 내용을 기준으로 고치니 내용이 섞이거나 저장이 실패한다.
	// 2. 서로 다른 레시피를 처음 넣는 요청끼리 갭 잠금으로 교착할 수 있다.
	@Transactional(isolation = Isolation.READ_COMMITTED)
	public RegisteredRecipe register(String source, String sourceRecipeId, RecipeContent content) {
		rejectUnknownIngredients(content.ingredients());
		Optional<Recipe> registered = recipeRepository.findWithLockBySourceAndSourceRecipeId(source, sourceRecipeId);
		if (registered.isPresent()) {
			registered.get().replaceContent(content, clock.instant());
			return new RegisteredRecipe(registered.get().getId(), false);
		}
		Recipe recipe = Recipe.create(source, sourceRecipeId, content, clock.instant());
		ConcurrentSave.duplicateToConflict("같은 레시피를 등록하는 요청이 겹쳤습니다. 다시 보내 주세요.",
				() -> recipeRepository.saveAndFlush(recipe));
		return new RegisteredRecipe(recipe.getId(), true);
	}

	private void rejectUnknownIngredients(List<RecipeIngredient> ingredients) {
		List<Long> unknownIds = ingredientService
			.findUnknownIds(ingredients.stream().map(RecipeIngredient::ingredientId).toList());
		if (!unknownIds.isEmpty()) {
			throw new InvalidRequestException("재료 표준 사전에 없는 재료 id가 있습니다: "
					+ unknownIds.stream().map(String::valueOf).collect(Collectors.joining(", ")));
		}
	}

}
