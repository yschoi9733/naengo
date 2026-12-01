package com.naengo.common.security;

import jakarta.validation.constraints.NotBlank;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * 서버 사이 내부 API(/internal/**)를 부르는 쪽이 X-Internal-Token 헤더에 싣는 토큰. 값은 환경변수 INTERNAL_API_TOKEN으로 받고,
 * 비어 있으면 서버가 뜨지 않는다.
 */
@Validated
@ConfigurationProperties("naengo.internal-api")
public record InternalApiProperties(
		@NotBlank(message = "INTERNAL_API_TOKEN이 비어 있다 — 로컬은 레포 맨 위 .env에 넣는다") String token) {
}
