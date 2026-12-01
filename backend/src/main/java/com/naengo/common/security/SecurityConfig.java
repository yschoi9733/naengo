package com.naengo.common.security;

import java.nio.charset.StandardCharsets;

import jakarta.servlet.http.HttpServletResponse;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.annotation.Order;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.AnonymousAuthenticationFilter;

import com.naengo.common.error.ErrorResponse;

import tools.jackson.databind.json.JsonMapper;

@Configuration(proxyBeanMethods = false)
@EnableConfigurationProperties(InternalApiProperties.class)
class SecurityConfig {

	/**
	 * 서버 사이 내부 API. 쿠키 없이 X-Internal-Token 헤더로만 확인하므로 세션과 CSRF 확인을 쓰지 않는다.
	 */
	@Bean
	@Order(1)
	SecurityFilterChain internalApiFilterChain(HttpSecurity http, InternalApiProperties properties,
			JsonMapper jsonMapper) throws Exception {
		return http.securityMatcher("/internal/**")
			.authorizeHttpRequests(requests -> requests.anyRequest().authenticated())
			.addFilterBefore(new InternalTokenFilter(properties.token()), AnonymousAuthenticationFilter.class)
			.exceptionHandling(handling -> handling.authenticationEntryPoint(unauthorized(jsonMapper)))
			.sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
			.csrf(AbstractHttpConfigurer::disable)
			.requestCache(AbstractHttpConfigurer::disable)
			.formLogin(AbstractHttpConfigurer::disable)
			.httpBasic(AbstractHttpConfigurer::disable)
			.logout(AbstractHttpConfigurer::disable)
			.build();
	}

	/**
	 * /internal/** 밖의 모든 주소(웹 API /api/v1/**, 상태 확인 /actuator/health 등). 로그인을 만들기 전까지 인증 없이 허용한다.
	 * 그래서 Actuator 엔드포인트를 더 열면(application.yml) 인증 없이 열린다. CSRF 확인은 기본값대로 켜 두어 상태를 바꾸는 요청
	 * (POST·PUT·PATCH·DELETE 등)은 CSRF 토큰 없이 403이다. 웹 쪽 CSRF와 세션은 로그인 이슈에서 정한다.
	 */
	@Bean
	@Order(2)
	SecurityFilterChain webFilterChain(HttpSecurity http) throws Exception {
		return http.authorizeHttpRequests(requests -> requests.anyRequest().permitAll())
			.formLogin(AbstractHttpConfigurer::disable)
			.httpBasic(AbstractHttpConfigurer::disable)
			.logout(AbstractHttpConfigurer::disable)
			.build();
	}

	private static AuthenticationEntryPoint unauthorized(JsonMapper jsonMapper) {
		return (request, response, ex) -> {
			response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
			response.setHeader(HttpHeaders.WWW_AUTHENTICATE, InternalTokenFilter.HEADER);
			response.setContentType(MediaType.APPLICATION_JSON_VALUE);
			response.setCharacterEncoding(StandardCharsets.UTF_8);
			jsonMapper.writeValue(response.getOutputStream(), new ErrorResponse("내부 API 토큰이 없거나 맞지 않습니다."));
		};
	}

}
