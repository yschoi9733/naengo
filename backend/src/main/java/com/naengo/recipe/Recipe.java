package com.naengo.recipe;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import jakarta.persistence.CollectionTable;
import jakarta.persistence.Column;
import jakarta.persistence.ElementCollection;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.OrderColumn;

import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

/**
 * 레시피 원본. 채팅 답의 레시피 카드와 상세 화면이 읽는 정본이다. 출처 사이트(source)와 그 사이트의 레시피 번호(sourceRecipeId)로
 * 가리키고, 둘은 바뀌지 않는다.
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Recipe {

	static final int MAX_SOURCE_LENGTH = 50;

	static final int MAX_SOURCE_RECIPE_ID_LENGTH = 100;

	static final int MAX_SOURCE_URL_LENGTH = 1000;

	static final int MAX_NAME_LENGTH = 100;

	static final int MAX_STEP_LENGTH = 1000;

	@Id
	@GeneratedValue(strategy = GenerationType.IDENTITY)
	private Long id;

	@Column(nullable = false, updatable = false, length = MAX_SOURCE_LENGTH)
	private String source;

	@Column(nullable = false, updatable = false, length = MAX_SOURCE_RECIPE_ID_LENGTH)
	private String sourceRecipeId;

	@Column(nullable = false, length = MAX_SOURCE_URL_LENGTH)
	private String sourceUrl;

	@Column(nullable = false, length = MAX_NAME_LENGTH)
	private String name;

	private Integer servings;

	private Integer cookMinutes;

	@ElementCollection
	@CollectionTable(name = "recipe_ingredient", joinColumns = @JoinColumn(name = "recipe_id"))
	@OrderColumn(name = "position", nullable = false)
	private List<RecipeIngredient> ingredients = new ArrayList<>();

	@ElementCollection
	@CollectionTable(name = "recipe_step", joinColumns = @JoinColumn(name = "recipe_id"))
	@OrderColumn(name = "position", nullable = false)
	@Column(name = "description", nullable = false, length = MAX_STEP_LENGTH)
	private List<String> steps = new ArrayList<>();

	@Column(nullable = false, updatable = false)
	private Instant createdAt;

	@Column(nullable = false)
	private Instant updatedAt;

	public static Recipe create(String source, String sourceRecipeId, RecipeContent content, Instant now) {
		Recipe recipe = new Recipe();
		recipe.source = source;
		recipe.sourceRecipeId = sourceRecipeId;
		recipe.createdAt = now;
		recipe.write(content, now);
		return recipe;
	}

	/**
	 * id와 출처, 만든 시각은 그대로 두고 내용을 통째로 바꾼다. 좋아요와 스크랩 등이 레시피 id를 가리키기 때문이다. 내용이 그대로면(응답을 받지
	 * 못해 다시 보낸 요청) 바뀐 시각도 그대로 둔다.
	 */
	public void replaceContent(RecipeContent content, Instant now) {
		if (!content.equals(new RecipeContent(name, servings, cookMinutes, sourceUrl, ingredients, steps))) {
			write(content, now);
		}
	}

	private void write(RecipeContent content, Instant now) {
		name = content.name();
		servings = content.servings();
		cookMinutes = content.cookMinutes();
		sourceUrl = content.sourceUrl();
		ingredients.clear();
		ingredients.addAll(content.ingredients());
		steps.clear();
		steps.addAll(content.steps());
		updatedAt = now;
	}

	public List<RecipeIngredient> getIngredients() {
		return Collections.unmodifiableList(ingredients);
	}

	public List<String> getSteps() {
		return Collections.unmodifiableList(steps);
	}

}
