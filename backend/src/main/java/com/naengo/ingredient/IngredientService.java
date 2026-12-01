package com.naengo.ingredient;

import java.util.Collection;
import java.util.List;
import java.util.Set;

import org.hibernate.exception.ConstraintViolationException;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.naengo.common.error.ConflictException;
import com.naengo.common.error.NotFoundException;

import lombok.RequiredArgsConstructor;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class IngredientService {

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

	// 위 확인과 저장 사이에 다른 요청이 같은 이름을 넣으면 DB의 이름 유니크 제약이 막는다. 그것도 409로 돌려준다
	private static void flushRejectingUsedNames(Runnable flush) {
		try {
			flush.run();
		}
		catch (DataIntegrityViolationException ex) {
			if (isUniqueViolation(ex)) {
				throw new ConflictException("이미 쓰인 이름이 있습니다. 재료 목록을 다시 받아 확인해 주세요.");
			}
			throw ex;
		}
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
