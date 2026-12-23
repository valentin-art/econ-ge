import importlib.util


def test_src_features_package_is_gone():
    assert importlib.util.find_spec("src.features") is None


def test_bea_transforms_package_is_importable():
    assert importlib.util.find_spec("src.transforms.bea") is not None
