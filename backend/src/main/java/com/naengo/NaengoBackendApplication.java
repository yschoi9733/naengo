package com.naengo;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.security.autoconfigure.UserDetailsServiceAutoConfiguration;

// 로그인 사용자는 로그인 이슈에서 만든다. 그 전까지 Spring Security가 임시 사용자와 비밀번호를 만들어 로그에 찍지 않게 끈다
@SpringBootApplication(exclude = UserDetailsServiceAutoConfiguration.class)
public class NaengoBackendApplication {

	public static void main(String[] args) {
		SpringApplication.run(NaengoBackendApplication.class, args);
	}

}
