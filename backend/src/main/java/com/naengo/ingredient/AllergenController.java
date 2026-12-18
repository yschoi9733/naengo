package com.naengo.ingredient;

import java.util.Arrays;
import java.util.List;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 가입·알레르기 설정 화면이 체크박스를 그릴 때와 AI 서버가 재료를 맞출 때 부른다. 로그인 없이 부를 수 있다.
 */
@RestController
@RequestMapping("/api/v1/allergens")
class AllergenController {

	@GetMapping
	List<AllergenResponse> findAll() {
		return Arrays.stream(Allergen.values()).map(AllergenResponse::from).toList();
	}

}
