package com.naengo.recipe;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;

import java.sql.SQLException;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;

import org.hibernate.exception.ConstraintViolationException;
import org.hibernate.exception.ConstraintViolationException.ConstraintKind;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.Spy;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.dao.DataIntegrityViolationException;

import com.naengo.common.error.ConflictException;
import com.naengo.ingredient.IngredientService;

/**
 * 없는 레시피임을 확인한 뒤 저장하다 DB 제약에 걸리는 경우(두 요청이 같은 레시피를 동시에 처음 넣을 때). 실제 DB가 이 오류를 UNIQUE로
 * 내는지는 InternalRecipeApiTests가 본다.
 */
@ExtendWith(MockitoExtension.class)
class RecipeServiceTests {

	@Mock
	RecipeRepository recipeRepository;

	@Mock
	IngredientService ingredientService;

	@Spy
	Clock clock = Clock.fixed(Instant.parse("2026-12-13T00:00:00Z"), ZoneOffset.UTC);

	@InjectMocks
	RecipeService recipeService;

	@Test
	void 처음_저장하다_출처_유니크_제약에_걸리면_409로_바꾼다() {
		given(recipeRepository.findWithLockBySourceAndSourceRecipeId("10000recipe", "1")).willReturn(Optional.empty());
		given(recipeRepository.saveAndFlush(any())).willThrow(new DataIntegrityViolationException("제약 위반",
				new ConstraintViolationException("제약 위반", new SQLException(), null, ConstraintKind.UNIQUE,
						"uk_recipe_source")));

		assertThatThrownBy(() -> recipeService.register("10000recipe", "1",
				new RecipeContent("물", null, null, "https://example.com/1",
						List.of(new RecipeIngredient(1L, "물", null)), List.of("따른다."))))
			.isInstanceOf(ConflictException.class)
			.hasMessage("같은 레시피를 등록하는 요청이 겹쳤습니다. 다시 보내 주세요.");
	}

}
