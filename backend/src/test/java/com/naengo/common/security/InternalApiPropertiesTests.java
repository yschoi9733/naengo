package com.naengo.common.security;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import org.springframework.context.annotation.Configuration;

/**
 * 내부 토큰이 없거나 비어 있으면 서버가 뜨지 않는다. application.yml은 환경변수가 없을 때 빈 값을 넘긴다.
 */
class InternalApiPropertiesTests {

	private final ApplicationContextRunner runner = new ApplicationContextRunner()
		.withUserConfiguration(PropertiesConfig.class);

	@Test
	void 토큰이_없으면_뜨지_않는다() {
		runner.run(context -> assertThat(context).hasFailed()
			.getFailure()
			.rootCause()
			.hasMessageContaining("INTERNAL_API_TOKEN이 비어 있다"));
	}

	@Test
	void 토큰이_비거나_공백뿐이면_뜨지_않는다() {
		runner.withPropertyValues("naengo.internal-api.token=").run(context -> assertThat(context).hasFailed());
		runner.withPropertyValues("naengo.internal-api.token=  ").run(context -> assertThat(context).hasFailed());
	}

	@Test
	void 토큰에_공백이나_ASCII가_아닌_글자가_있으면_뜨지_않는다() {
		runner.withPropertyValues("naengo.internal-api.token=내부토큰")
			.run(context -> assertThat(context).hasFailed()
				.getFailure()
				.rootCause()
				.hasMessageContaining("공백 없는 ASCII 글자"));
		runner.withPropertyValues("naengo.internal-api.token=a b").run(context -> assertThat(context).hasFailed());
	}

	@Test
	void 토큰이_있으면_뜬다() {
		runner.withPropertyValues("naengo.internal-api.token=secret")
			.run(context -> assertThat(context.getBean(InternalApiProperties.class).token()).isEqualTo("secret"));
	}

	@Configuration(proxyBeanMethods = false)
	@EnableConfigurationProperties(InternalApiProperties.class)
	static class PropertiesConfig {

	}

}
