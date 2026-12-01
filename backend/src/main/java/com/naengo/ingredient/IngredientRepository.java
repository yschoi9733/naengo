package com.naengo.ingredient;

import java.util.Collection;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

interface IngredientRepository extends JpaRepository<Ingredient, Long> {

	// 이름과 알레르기 코드는 읽을 때 묶어서 가져온다(application.yml의 default_batch_fetch_size). 둘을 한 쿼리로 fetch join 하면
	// 재료마다 "이름 수 × 알레르기 수" 행이 넘어온다
	List<Ingredient> findAllByOrderByIdAsc();

	/** 주어진 이름 가운데 이미 어느 재료의 표준 이름이나 다른 이름으로 쓰인 것. */
	@Query("select n from Ingredient i join i.names n where n in :names order by n")
	List<String> findUsedNames(@Param("names") Collection<String> names);

}
