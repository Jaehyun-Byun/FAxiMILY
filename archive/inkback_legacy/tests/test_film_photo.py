# (2026-12-09) @Jaehyun-Byun 필름 사진 다듬기(film_photo.py)가 그 시절 카메라처럼 날짜 도장 글자를 쓰고, 받은 그림을 인화지 비율(3:2)로 자르고, 이미지 모델 없이 사진 자리를 그리는지 확인하는 테스트입니다.

from datetime import date

import numpy as np
import pytest
from PIL import Image

import film_photo


@pytest.mark.parametrize("day, text", [(date(1997, 9, 9), "'97 9 9"), (date(2001, 12, 25), "'01 12 25"), (date(1985, 3, 1), "'85 3 1"), (None, "")])
def test_date_stamp_text(day, text):
    """필름 카메라의 날짜 도장: 두 자리 해, 앞에 0을 붙이지 않은 달과 날. 날짜를 모르면 찍지 않는다."""
    assert film_photo.stamp_text(day) == text


@pytest.mark.parametrize("year, era", [(1981, "1980s"), (1989, "1980s"), (1990, "1990s"), (1999, "1990s"), (2002, "2000s")])
def test_era(year, era):
    assert film_photo.era_of(year) == era


def orange_points(image: Image.Image) -> int:
    """오른쪽 아래 1/4에서 날짜 도장 색(주황)에 가까운 점의 수."""
    width, height = image.size
    corner = np.asarray(image.crop((width // 2, height // 2, width, height))).astype(int)
    red, green, blue = corner[..., 0], corner[..., 1], corner[..., 2]
    return int(((red > 200) & (green > 60) & (green < 200) & (blue < 140)).sum())


@pytest.mark.parametrize("year", [1985, 1997, 2003])
def test_finish_crops_to_a_print_and_stamps_the_date(year):
    """정사각형 그림도 인화지 비율(1200x800)로 자르고, 날짜 도장을 주면 오른쪽 아래에 주황 숫자가 찍힌다."""
    picture = Image.new("RGB", (640, 640), (70, 90, 120))
    plain = film_photo.finish(picture, year, seed=3)
    stamped = film_photo.finish(picture, year, "'97 9 9", seed=3)
    assert plain.size == stamped.size == film_photo.SIZE and stamped.mode == "RGB"
    assert orange_points(plain) == 0 and orange_points(stamped) > 50


def test_placeholder_is_a_print_sized_frame():
    """이미지 모델 없이 그리는 사진 자리: 같은 장면과 seed면 같은 그림이다. 계절을 몰라도(달이 없어도) 그린다."""
    first = film_photo.placeholder("자취방 창가에서 웃고 있다", 1997, 9, "'97 9 3", seed=1)
    assert first.size == film_photo.SIZE and first.mode == "RGB"
    assert film_photo.placeholder("자취방 창가에서 웃고 있다", 1997, 9, "'97 9 3", seed=1).tobytes() == first.tobytes()
    assert film_photo.placeholder("겨울 바다", 1985, None, seed=2).size == film_photo.SIZE
