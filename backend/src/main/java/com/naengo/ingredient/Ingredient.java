package com.naengo.ingredient;

import java.text.Normalizer;
import java.util.Collection;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;
import java.util.SortedSet;
import java.util.TreeSet;

import jakarta.persistence.CollectionTable;
import jakarta.persistence.Column;
import jakarta.persistence.ElementCollection;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;

import org.hibernate.annotations.SortNatural;

import com.naengo.common.error.ConflictException;
import com.naengo.common.error.InvalidRequestException;

import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

/**
 * 재료 표준 사전의 항목. 재료마다 표준 이름 하나와 다른 이름 여러 개("대파"의 "파"), 알레르기 코드 여러 개를 둔다.
 */
@Entity
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Ingredient {

	private static final int MAX_NAME_LENGTH = 50;

	@Id
	@GeneratedValue(strategy = GenerationType.IDENTITY)
	@Getter
	private Long id;

	@Getter
	@Column(nullable = false, length = MAX_NAME_LENGTH)
	private String name;

	// 표준 이름까지 담는다. 이름이 모든 재료를 통틀어 겹치지 않는 것은 이 테이블의 기본 키(name)가 지킨다.
	// 정렬해 두어 이름 행을 늘 같은 순서로 넣는다 — 이름이 겹치는 두 요청이 행을 서로 반대 순서로 잠가 교착하지 않게 한다.
	// 그 밖의 교착(먼저 넣은 요청이 롤백된 뒤 기다리던 요청끼리)은 IngredientService가 409로 바꾼다
	@ElementCollection
	@SortNatural
	@CollectionTable(name = "ingredient_name", joinColumns = @JoinColumn(name = "ingredient_id"))
	@Column(name = "name", nullable = false, length = MAX_NAME_LENGTH)
	private SortedSet<String> names = new TreeSet<>();

	@ElementCollection
	@CollectionTable(name = "ingredient_allergen", joinColumns = @JoinColumn(name = "ingredient_id"))
	@Enumerated(EnumType.STRING)
	@Column(name = "allergen", nullable = false, length = 30)
	private Set<Allergen> allergens = new HashSet<>();

	/**
	 * 알레르기 코드 목록은 꼭 받는다. 빈 목록은 "알레르기 표시 대상이 없음을 확인했다"는 뜻이라, 확인하지 않은 재료가 "알레르기 없음"으로
	 * 섞이지 않게 한다.
	 */
	public static Ingredient create(String name, Collection<String> aliases, Collection<Allergen> allergens) {
		Objects.requireNonNull(allergens, "allergens");
		Ingredient ingredient = new Ingredient();
		ingredient.name = normalizeName(name);
		ingredient.names.add(ingredient.name);
		for (String alias : aliases) {
			String normalized = normalizeName(alias);
			if (!ingredient.names.add(normalized)) {
				throw new InvalidRequestException("요청 안에 같은 이름이 두 번 들어 있습니다: " + normalized);
			}
		}
		ingredient.allergens.addAll(allergens);
		return ingredient;
	}

	/**
	 * 앞뒤 공백만 뺀다. 가운데 공백이나 표기 차이("대 파")를 맞추는 일은 AI 서버가 한다. 같은 글자가 다른 유니코드 조합(NFD)으로
	 * 들어와 이름 겹침 확인을 비켜 가지 않게 NFC로 맞춘다.
	 */
	public static String normalizeName(String raw) {
		String name = stripEdgeBlanks(Normalizer.normalize(raw, Normalizer.Form.NFC));
		if (name.isEmpty()) {
			throw new InvalidRequestException("재료 이름이 비어 있습니다.");
		}
		// 짝 없는 서러게이트(JSON의 "\uD800" 등)는 DB에 다른 글자(?)로 들어가 다른 이름과 겹쳐 보이므로 받지 않는다
		if (name.codePoints().anyMatch(codePoint -> Character.getType(codePoint) == Character.SURROGATE)) {
			throw new InvalidRequestException("재료 이름에 깨진 글자가 있습니다.");
		}
		// DB(VARCHAR)처럼 글자(코드 포인트) 수로 센다
		if (name.codePointCount(0, name.length()) > MAX_NAME_LENGTH) {
			throw new InvalidRequestException("재료 이름은 " + MAX_NAME_LENGTH + "자 이하로 적어 주세요.");
		}
		return name;
	}

	// String.strip()이 지우지 않는 것도 앞뒤에서 뺀다 — 웹 페이지에서 긁은 이름에 붙는 줄바꿈 없는 공백(&nbsp;, U+00A0)과 폭 없는
	// 공백·서식 문자(U+200B, U+FEFF, U+2060 등). 남겨 두면 "대파"와 겉보기에 같은 이름이 따로 저장된다. 정규식 대신 앞뒤에서 한
	// 글자씩 보는 것은, 가운데에 긴 공백이 든 이름에서 정규식이 제곱 시간을 쓰기 때문이다
	private static String stripEdgeBlanks(String value) {
		int start = 0;
		int end = value.length();
		while (start < end && isEdgeBlank(value.codePointAt(start))) {
			start += Character.charCount(value.codePointAt(start));
		}
		while (end > start && isEdgeBlank(value.codePointBefore(end))) {
			end -= Character.charCount(value.codePointBefore(end));
		}
		return value.substring(start, end);
	}

	private static boolean isEdgeBlank(int codePoint) {
		return switch (Character.getType(codePoint)) {
			case Character.SPACE_SEPARATOR, Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR, Character.CONTROL,
					Character.FORMAT ->
				true;
			default -> false;
		};
	}

	public void addAlias(String alias) {
		String normalized = normalizeName(alias);
		if (!names.add(normalized)) {
			throw new ConflictException("이미 쓰인 이름입니다: " + normalized);
		}
	}

	public SortedSet<String> getNames() {
		return Collections.unmodifiableSortedSet(names);
	}

	public List<String> getAliases() {
		return names.stream().filter(n -> !n.equals(name)).toList();
	}

	/** 법령 순서(열거형 순서)로 돌려준다. */
	public List<Allergen> getAllergens() {
		return allergens.stream().sorted().toList();
	}

}
