package com.naengo.recipe;

import java.util.Optional;

import jakarta.persistence.LockModeType;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;

interface RecipeRepository extends JpaRepository<Recipe, Long> {

	@Lock(LockModeType.PESSIMISTIC_WRITE)
	Optional<Recipe> findWithLockBySourceAndSourceRecipeId(String source, String sourceRecipeId);

}
