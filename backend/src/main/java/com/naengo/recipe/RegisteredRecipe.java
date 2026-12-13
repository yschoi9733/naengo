package com.naengo.recipe;

/** created는 새로 만들었으면 true, 있던 레시피를 바꿨으면 false다. */
public record RegisteredRecipe(Long id, boolean created) {
}
