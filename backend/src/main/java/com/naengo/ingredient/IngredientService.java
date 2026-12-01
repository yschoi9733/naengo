package com.naengo.ingredient;

import java.sql.SQLException;
import java.util.Collection;
import java.util.List;
import java.util.Set;

import org.hibernate.exception.ConstraintViolationException;
import org.springframework.core.NestedExceptionUtils;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.dao.PessimisticLockingFailureException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.naengo.common.error.ConflictException;
import com.naengo.common.error.NotFoundException;

import lombok.RequiredArgsConstructor;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class IngredientService {

	private static final String USED_NAME_RACE = "이미 쓰인 이름이 있습니다. 재료 목록을 다시 받아 확인해 주세요.";

	private final IngredientRepository ingredientRepository;

	public List<IngredientResponse> findAll() {
		return ingredientRepository.findAllByOrderByIdAsc().stream().map(IngredientResponse::from).toList();
	}

	@Transactional
	public IngredientResponse create(CreateIngredientRequest request) {
		Ingredient ingredient = Ingredient.create(request.name(), request.aliases(), request.allergens());
		rejectUsedNames(ingredient.getNames());
		flushRejectingUsedNames(() -> ingredientRepository.saveAndFlush(ingredient));
		return IngredientResponse.from(ingredient);
	}

	@Transactional
	public IngredientResponse addAlias(long ingredientId, AddAliasRequest request) {
		Ingredient ingredient = ingredientRepository.findById(ingredientId)
			.orElseThrow(() -> new NotFoundException("재료를 찾을 수 없습니다."));
		String alias = Ingredient.normalizeName(request.name());
		rejectUsedNames(Set.of(alias));
		ingredient.addAlias(alias);
		flushRejectingUsedNames(ingredientRepository::flush);
		return IngredientResponse.from(ingredient);
	}

	private void rejectUsedNames(Collection<String> names) {
		List<String> used = ingredientRepository.findUsedNames(names);
		if (!used.isEmpty()) {
			throw new ConflictException("이미 쓰인 이름입니다: " + String.join(", ", used));
		}
	}

	// 위 확인과 저장 사이에 다른 요청이 같은 이름을 넣으면 DB의 이름 유니크 제약이 막는다. 같은 이름 행을 기다리던 요청끼리 DB가
	// 교착으로 한쪽을 끊기도 한다(먼저 넣은 요청이 롤백될 때). 둘 다 이름이 겹친 것이니 409로 돌려준다
	private static void flushRejectingUsedNames(Runnable flush) {
		try {
			flush.run();
		}
		catch (PessimisticLockingFailureException ex) {
			// 잠금 대기 시간 초과처럼 이름 겹침과 상관없을 수 있는 잠금 실패는 그대로 던진다
			if (isDeadlock(ex)) {
				throw new ConflictException(USED_NAME_RACE);
			}
			throw ex;
		}
		catch (DataIntegrityViolationException ex) {
			if (isUniqueViolation(ex)) {
				throw new ConflictException(USED_NAME_RACE);
			}
			throw ex;
		}
	}

	// MySQL 교착은 오류 코드 1213, SQLState 40001이다
	private static boolean isDeadlock(PessimisticLockingFailureException ex) {
		return NestedExceptionUtils.getMostSpecificCause(ex) instanceof SQLException sql
				&& (sql.getErrorCode() == 1213 || "40001".equals(sql.getSQLState()));
	}

	static boolean isUniqueViolation(DataIntegrityViolationException ex) {
		for (Throwable cause = ex; cause != null; cause = cause.getCause()) {
			if (cause instanceof ConstraintViolationException violation) {
				return violation.getKind() == ConstraintViolationException.ConstraintKind.UNIQUE;
			}
		}
		return false;
	}

}
