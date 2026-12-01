package com.naengo.ingredient;

import java.util.Collection;
import java.util.List;

import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

interface IngredientRepository extends JpaRepository<Ingredient, Long> {

	@EntityGraph(attributePaths = { "names", "allergens" })
	List<Ingredient> findAllByOrderByIdAsc();

	/** 주어진 이름 가운데 이미 어느 재료의 표준 이름이나 다른 이름으로 쓰인 것. */
	@Query("select n from Ingredient i join i.names n where n in :names order by n")
	List<String> findUsedNames(@Param("names") Collection<String> names);

}
