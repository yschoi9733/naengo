package com.naengo.ingredient;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;

import java.sql.SQLException;
import java.util.List;

import org.hibernate.exception.ConstraintViolationException;
import org.hibernate.exception.ConstraintViolationException.ConstraintKind;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.dao.CannotAcquireLockException;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.dao.PessimisticLockingFailureException;

import com.naengo.common.error.ConflictException;

/**
 * 이름 확인을 지난 뒤 저장하다 DB 제약에 걸리는 경우(두 요청이 같은 이름을 동시에 넣을 때). 실제 DB가 이 오류를 UNIQUE로 내는지는
 * InternalIngredientApiTests가 본다.
 */
@ExtendWith(MockitoExtension.class)
class IngredientServiceTests {

	@Mock
	IngredientRepository ingredientRepository;

	@InjectMocks
	IngredientService ingredientService;

	@Test
	void 저장하다_이름_유니크_제약에_걸리면_409로_바꾼다() {
		given(ingredientRepository.findUsedNames(any())).willReturn(List.of());
		given(ingredientRepository.saveAndFlush(any())).willThrow(violation(ConstraintKind.UNIQUE));

		assertThatThrownBy(() -> ingredientService.create(new CreateIngredientRequest("대파", null, List.of())))
			.isInstanceOf(ConflictException.class);
	}

	@Test
	void 같은_이름을_기다리던_요청끼리_교착으로_끊기면_409로_바꾼다() {
		given(ingredientRepository.findUsedNames(any())).willReturn(List.of());
		given(ingredientRepository.saveAndFlush(any())).willThrow(new CannotAcquireLockException("교착",
				new SQLException("Deadlock found when trying to get lock", "40001", 1213)));

		assertThatThrownBy(() -> ingredientService.create(new CreateIngredientRequest("대파", null, List.of())))
			.isInstanceOf(ConflictException.class);
	}

	@Test
	void 교착이_아닌_잠금_실패는_그대로_던진다() {
		given(ingredientRepository.findUsedNames(any())).willReturn(List.of());
		given(ingredientRepository.saveAndFlush(any())).willThrow(new CannotAcquireLockException("대기 시간 초과",
				new SQLException("Lock wait timeout exceeded; try restarting transaction", "40001", 1205)));

		assertThatThrownBy(() -> ingredientService.create(new CreateIngredientRequest("대파", null, List.of())))
			.isInstanceOf(PessimisticLockingFailureException.class);
	}

	@Test
	void 이름_겹침이_아닌_DB_제약_위반은_그대로_던진다() {
		given(ingredientRepository.findUsedNames(any())).willReturn(List.of());
		given(ingredientRepository.saveAndFlush(any())).willThrow(violation(ConstraintKind.FOREIGN_KEY));

		assertThatThrownBy(() -> ingredientService.create(new CreateIngredientRequest("대파", null, List.of())))
			.isInstanceOf(DataIntegrityViolationException.class);
	}

	private static DataIntegrityViolationException violation(ConstraintKind kind) {
		return new DataIntegrityViolationException("제약 위반",
				new ConstraintViolationException("제약 위반", new SQLException(), null, kind, "constraint"));
	}

}
