package com.naengo.ingredient;

import java.util.Collection;
import java.util.List;
import java.util.Set;
import java.util.SortedSet;
import java.util.TreeSet;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.naengo.common.error.ConcurrentSave;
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

	/** 사전에 없는 재료 id를 작은 순서로 돌려준다. */
	public List<Long> findUnknownIds(Collection<Long> ids) {
		SortedSet<Long> unknown = new TreeSet<>(ids);
		unknown.removeAll(ingredientRepository.findExistingIds(ids));
		return List.copyOf(unknown);
	}

	@Transactional
	public IngredientResponse create(CreateIngredientRequest request) {
		Ingredient ingredient = Ingredient.create(request.name(), request.aliases(), request.allergens());
		rejectUsedNames(ingredient.getNames());
		ConcurrentSave.duplicateToConflict(USED_NAME_RACE, () -> ingredientRepository.saveAndFlush(ingredient));
		return IngredientResponse.from(ingredient);
	}

	@Transactional
	public IngredientResponse addAlias(long ingredientId, AddAliasRequest request) {
		Ingredient ingredient = ingredientRepository.findById(ingredientId)
			.orElseThrow(() -> new NotFoundException("재료를 찾을 수 없습니다."));
		String alias = Ingredient.normalizeName(request.name());
		rejectUsedNames(Set.of(alias));
		ingredient.addAlias(alias);
		ConcurrentSave.duplicateToConflict(USED_NAME_RACE, ingredientRepository::flush);
		return IngredientResponse.from(ingredient);
	}

	private void rejectUsedNames(Collection<String> names) {
		List<String> used = ingredientRepository.findUsedNames(names);
		if (!used.isEmpty()) {
			throw new ConflictException("이미 쓰인 이름입니다: " + String.join(", ", used));
		}
	}

}
