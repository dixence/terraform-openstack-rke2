# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

from typing import Dict

import pytest

from nodes import PROFILES, render_profile, tofu


@pytest.fixture(scope="session")
def renders(tmp_path_factory) -> Dict[str, dict]:
    try:
        tofu("init", "-input=false", "-backend=false")
        state_dir = tmp_path_factory.mktemp("tofu")
        return {
            name: render_profile(variables, state_dir / f"{name}.tfstate")
            for name, variables in PROFILES.items()
        }
    except RuntimeError as err:
        raise pytest.fail.Exception(str(err)) from err
