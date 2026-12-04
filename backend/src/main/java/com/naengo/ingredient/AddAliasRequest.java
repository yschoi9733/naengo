package com.naengo.ingredient;

import jakarta.validation.constraints.NotBlank;

public record AddAliasRequest(@NotBlank(message = "더할 다른 이름을 적어 주세요.") String name) {
}
