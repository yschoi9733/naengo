package com.naengo.ingredient;

import lombok.Getter;
import lombok.RequiredArgsConstructor;

/**
 * 알레르기 유발물질 표시 대상. 「식품 등의 표시·광고에 관한 법률 시행규칙」 [별표 2] Ⅰ. 1. 가목(2024. 12. 30. 개정, 현행 총리령
 * 제2173호)과 대조했고 순서도 그대로다. API와 DB에 상수 이름을 코드로 쓰니 이름을 바꾸지 않는다.
 * 총리령 제2173호(2026. 11. 26. 공포)가 참깨·들깨·아몬드·캐슈너트를 더했고, 2028. 1. 1.부터 적용된다.
 */
@Getter
@RequiredArgsConstructor
public enum Allergen {

	EGG("알류(가금류만 해당)"),
	MILK("우유"),
	BUCKWHEAT("메밀"),
	PEANUT("땅콩"),
	SOYBEAN("대두"),
	WHEAT("밀"),
	MACKEREL("고등어"),
	CRAB("게"),
	SHRIMP("새우"),
	PORK("돼지고기"),
	PEACH("복숭아"),
	TOMATO("토마토"),
	SULFITE("아황산류"),
	WALNUT("호두"),
	CHICKEN("닭고기"),
	BEEF("쇠고기"),
	SQUID("오징어"),
	SHELLFISH("조개류(굴·전복·홍합 포함)"),
	PINE_NUT("잣");

	private final String koreanName;

}
