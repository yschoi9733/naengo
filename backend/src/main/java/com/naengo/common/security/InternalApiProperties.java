package com.naengo.common.security;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * 서버 사이 내부 API(/internal/**)를 부르는 쪽이 X-Internal-Token 헤더에 싣는 토큰. 값은 환경변수 INTERNAL_API_TOKEN으로 받고,
 * 비어 있으면 서버가 뜨지 않는다. HTTP 헤더 값은 바이트를 그대로 글자로 읽혀(ISO-8859-1) 한글 같은 글자는 보낸 값과 어긋나므로,
 * 공백 없는 ASCII 글자만 받는다.
 */
@Validated
@ConfigurationProperties("naengo.internal-api")
public record InternalApiProperties(
		@NotBlank(message = "INTERNAL_API_TOKEN이 비어 있다 — ./gradlew bootRun은 레포 맨 위 .env에서 읽고, IDE나 jar로 띄울 때는 환경변수로 넘긴다")
		@Pattern(regexp = "[!-~]+", message = "INTERNAL_API_TOKEN은 공백 없는 ASCII 글자(영문·숫자·기호)로만 적는다")
		String token) {
}
