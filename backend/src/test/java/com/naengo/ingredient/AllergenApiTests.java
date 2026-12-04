package com.naengo.ingredient;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.testcontainers.junit.jupiter.Testcontainers;

import com.naengo.TestcontainersConfiguration;

@Testcontainers(disabledWithoutDocker = true)
@Import(TestcontainersConfiguration.class)
@SpringBootTest
@AutoConfigureMockMvc
class AllergenApiTests {

	@Autowired
	MockMvcTester mvc;

	@Test
	void 로그인과_토큰_없이_알레르기_코드와_이름을_법령_순서대로_돌려준다() {
		assertThat(mvc.get().uri("/api/v1/allergens")).hasStatusOk()
			.bodyJson()
			.isStrictlyEqualTo("""
					[
					  {"code": "EGG", "name": "알류(가금류만 해당)"},
					  {"code": "MILK", "name": "우유"},
					  {"code": "BUCKWHEAT", "name": "메밀"},
					  {"code": "PEANUT", "name": "땅콩"},
					  {"code": "SOYBEAN", "name": "대두"},
					  {"code": "WHEAT", "name": "밀"},
					  {"code": "MACKEREL", "name": "고등어"},
					  {"code": "CRAB", "name": "게"},
					  {"code": "SHRIMP", "name": "새우"},
					  {"code": "PORK", "name": "돼지고기"},
					  {"code": "PEACH", "name": "복숭아"},
					  {"code": "TOMATO", "name": "토마토"},
					  {"code": "SULFITE", "name": "아황산류"},
					  {"code": "WALNUT", "name": "호두"},
					  {"code": "CHICKEN", "name": "닭고기"},
					  {"code": "BEEF", "name": "쇠고기"},
					  {"code": "SQUID", "name": "오징어"},
					  {"code": "SHELLFISH", "name": "조개류(굴·전복·홍합 포함)"},
					  {"code": "PINE_NUT", "name": "잣"}
					]
					""");
	}

}
