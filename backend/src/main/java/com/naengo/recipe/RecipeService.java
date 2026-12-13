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

	/**
	 * 같은 레시피를 바꾸는 요청 둘이 겹쳐 재료 줄과 단계가 섞이지 않게 레시피 행을 잠그고 바꾼다. READ_COMMITTED로 두는 이유는 둘이다.
	 * MySQL 기본값(REPEATABLE_READ)에서는 잠금을 기다린 요청이 기다리기 전의 재료 줄을 읽어 잘못 바꾸고, 없는 레시피를 잠그며 읽을 때
	 * 그 둘레까지 잠가 서로 다른 레시피를 처음 넣는 요청끼리 교착할 수 있다.
	 */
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
