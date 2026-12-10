"""Runs tests against long and short OSeMOSYS implementations and various solvers

Checks::

- OSeMOSYS Short formulation
- OSeMOSYS Long formulation
- OSeMOSYS Fast formulation

and solvers::

- GLPSOL
- CBC [awaiting release of otoole v0.7]

"""

import os
import re
from pathlib import Path
from pytest import fixture
import pytest
import pandas as pd
from typing import Tuple, Any

import tempfile

from subprocess import run

MODEL_FILES = {
    "long": "osemosys.txt",
    "short": "osemosys_short.txt",
    "fast": "osemosys_fast.txt",
}


@fixture()
def get_folder():
    return os.path.dirname(os.path.abspath(__file__))


@fixture(
    scope="function",
    params=[("glpk", "long"), ("glpk", "short"), (("glpk", "fast"))],
    ids=["glpk-long", "glpk-short", "glpk-fast"],
)
def run_model(request, tmpdir, get_folder) -> Tuple[Any, str]:
    """This parameterised pytest fixture is used to run the different OSeMOSYS formulations

    The short, long and fast versions of the code are run for GLPK

    With the addition of a post-processing script for CBC, it will be possible to include
    CBC in the same tests.

    """

    model_file = os.path.join(get_folder, "../src", MODEL_FILES[request.param[1]])

    results_folder = str(tmpdir.mkdir("results"))

    os.chdir(os.path.join(results_folder, ".."))

    data_file = os.path.join(get_folder, "utopia.txt")

    if request.param[0] == "glpk":

        arguments = ["glpsol", "-m", model_file, "-d", data_file]
        output = run(arguments, capture_output=True, text=True)
        return output, os.path.join(results_folder)

    elif request.param[0] == "cbc":

        lp_file = tempfile.NamedTemporaryFile(suffix=".lp").name

        arguments = [
            "glpsol",
            "-m",
            model_file,
            "-d",
            data_file,
            "--wlp",
            lp_file,
            "--check",
        ]
        run(arguments)

        cbc_results_file = os.path.join(results_folder, "results.txt")

        arguments = ["cbc", lp_file, "-sec", "15", "solve", "-solu", cbc_results_file]
        output = run(arguments)
        # Add post-processing for CBC results here
        return output, cbc_results_file


@pytest.mark.parametrize("formulation", MODEL_FILES)
@pytest.mark.parametrize(
    ("method", "objective"),
    [(1, "2.944686269e+04"), (2, "3.027835708e+04")],
    ids=["sinking_fund", "straight_line"],
)
def test_salvage_value_follows_depreciation_method(
    formulation: str, method: int, objective: str, tmp_path: Path, get_folder: str
) -> None:
    (tmp_path / "results").mkdir()
    model_file = Path(get_folder).parent / "src" / MODEL_FILES[formulation]
    data = Path(get_folder, "utopia.txt").read_text(encoding="utf-8")
    data_file = tmp_path / "utopia.txt"
    data_file.write_text(
        data.replace(
            "param DepreciationMethod default 1 :=;",
            f"param DepreciationMethod default {method} :=;",
        ),
        encoding="utf-8",
    )
    output = run(
        ["glpsol", "-m", str(model_file), "-d", str(data_file)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert output.returncode == 0, output
    assert "OPTIMAL LP SOLUTION FOUND" in output.stdout, output
    objective_lines = [line for line in output.stdout.splitlines() if "obj =" in line]
    assert objective_lines, output
    assert objective_lines[-1].split("obj =", 1)[1].split()[0] == objective


@pytest.mark.parametrize("formulation", MODEL_FILES)
def test_storage_bound_uses_previous_daytype(
    formulation: str, tmpdir, get_folder: str
) -> None:
    tmpdir.mkdir("results")
    os.chdir(tmpdir)
    model_file = os.path.join(get_folder, "../src", MODEL_FILES[formulation])
    data_file = os.path.join(get_folder, "issue_114.txt")
    output = run(
        ["glpsol", "-m", model_file, "-d", data_file], capture_output=True, text=True
    )
    assert "OPTIMAL LP SOLUTION FOUND" in output.stdout
    assert "obj =   3.153640000e+03" in output.stdout


@pytest.mark.parametrize("formulation", MODEL_FILES)
def test_re_target_weighs_tagged_fuel_by_yearsplit(
    formulation: str, tmpdir, get_folder: str
) -> None:
    tmpdir.mkdir("results")
    os.chdir(tmpdir)
    model_file = os.path.join(get_folder, "../src", MODEL_FILES[formulation])
    data_file = os.path.join(get_folder, "issue_113.txt")
    output = run(
        ["glpsol", "-m", model_file, "-d", data_file], capture_output=True, text=True
    )
    assert "OPTIMAL LP SOLUTION FOUND" in output.stdout
    assert "obj =   1.366260102e+02" in output.stdout


@pytest.mark.parametrize("formulation", MODEL_FILES)
@pytest.mark.parametrize(
    ("data_file", "objective", "activity"),
    [
        (
            "issue_116_net_zero.txt",
            "5.269860394e+02",
            {"WIND": 100, "OFFSHORE": 60, "DAC": 20},
        ),
        (
            "issue_116_net_negative.txt",
            "5.269860394e+02",
            {"WIND": 100, "OFFSHORE": 60, "DAC": 20},
        ),
        ("issue_116_limit.txt", "1.951800146e+02", {"CAPTURE": 100}),
        (
            "issue_116_penalty.txt",
            "1.366260102e+02",
            {"WIND": 100, "OFFSHORE": 60, "DAC": 20},
        ),
    ],
    ids=["net_zero", "net_negative", "limit", "penalty_credits_removal"],
)
def test_negative_emission_activity_ratio(
    tmp_path,
    get_folder: str,
    formulation: str,
    data_file: str,
    objective: str,
    activity: dict[str, float],
) -> None:
    (tmp_path / "results").mkdir()
    model_file = os.path.join(get_folder, "../src", MODEL_FILES[formulation])
    arguments = ["glpsol", "-m", model_file, "-d", os.path.join(get_folder, data_file)]
    output = run(arguments, capture_output=True, text=True, cwd=tmp_path)
    assert "OPTIMAL LP SOLUTION FOUND" in output.stdout
    assert f"obj =   {objective}" in output.stdout
    result = pd.read_csv(tmp_path / "results" / "TotalTechnologyAnnualActivity.csv")
    assert dict(zip(result.TECHNOLOGY, result.VALUE)) == pytest.approx(activity)


@pytest.mark.parametrize("demand", ["SpecifiedAnnualDemand", "AccumulatedAnnualDemand"])
@pytest.mark.parametrize("formulation", MODEL_FILES)
def test_demand_without_producer_is_infeasible(
    formulation: str, demand: str, tmp_path: Path, get_folder: str
) -> None:
    (tmp_path / "results").mkdir()
    os.chdir(tmp_path)
    model_file = os.path.join(get_folder, "../src", MODEL_FILES[formulation])
    data = Path(get_folder, "issue_117.txt").read_text()
    data = data.replace(
        "SpecifiedAnnualDemand default 0 := [R1,ELC,2020] 100;",
        "SpecifiedAnnualDemand default 0;",
    )
    data = data.replace(
        f"{demand} default 0;", f"{demand} default 0 := [R1,ELC,2020] 100;"
    )
    data_file = tmp_path / "data.txt"
    data_file.write_text(data)
    output = run(
        ["glpsol", "-m", model_file, "-d", str(data_file)],
        capture_output=True,
        text=True,
    )
    assert "PROBLEM HAS NO PRIMAL FEASIBLE SOLUTION" in output.stdout, output.stdout


class TestOsemosysOutputs:
    def test_mathprog_run_normal(self, run_model):
        output, results_folder = run_model
        try:
            assert "OPTIMAL LP SOLUTION FOUND" in output.stdout
        except AssertionError as ex:
            raise AssertionError(str(ex), output)
        assert "obj =   2.944686269e+04" in output.stdout

    def test_results_exist(self, run_model):
        """OSeMOSYS short and long versions should produce 29 CSV files

        These are placed into the folder specified by the ``ResultPath``
        parameter
        """
        _, results_folder = run_model
        print(results_folder)
        assert os.path.exists(str(results_folder))
        print(os.listdir(str(results_folder)))
        assert len(os.listdir(str(results_folder))) == 30

    def test_results_read_accumulated_new_capacity(self, run_model):
        """ """
        _, results_folder = run_model
        result_file = os.path.join(str(results_folder), "AccumulatedNewCapacity.csv")
        actual = pd.read_csv(result_file)
        actual = actual[actual.YEAR == 2010].reset_index(drop=True)

        expected = pd.DataFrame(
            columns=["REGION", "TECHNOLOGY", "YEAR", "VALUE"],
            data=[
                ["UTOPIA", "E01", 2010, 2.279801],
                ["UTOPIA", "E31", 2010, 0.110000],
                ["UTOPIA", "IMPDSL1", 2010, 77.597496],
                ["UTOPIA", "IMPHCO1", 2010, 191.565506],
                ["UTOPIA", "RHE", 2010, 46.867723],
                ["UTOPIA", "RHO", 2010, 46.135248],
                ["UTOPIA", "RL1", 2010, 18.901890],
                ["UTOPIA", "SRE", 2010, 0.100000],
                ["UTOPIA", "TXD", 2010, 11.690000],
                ["UTOPIA", "RIV", 2010, 5.587785],
            ],
        )

        pd.testing.assert_frame_equal(actual, expected)

    def test_results_read_new_capacity(self, run_model):
        """ """
        _, results_folder = run_model

        result_file = os.path.join(str(results_folder), "NewCapacity.csv")
        actual = pd.read_csv(result_file)
        actual = (
            actual.groupby(by=["REGION", "TECHNOLOGY"], as_index=False)
            .sum()
            .drop(columns="YEAR")
        )

        expected = pd.DataFrame(
            columns=["REGION", "TECHNOLOGY", "VALUE"],
            data=[
                ["UTOPIA", "E01", 2.279801],
                ["UTOPIA", "E31", 0.110000],
                ["UTOPIA", "IMPDSL1", 1717.805326],
                ["UTOPIA", "IMPHCO1", 1451.847478],
                ["UTOPIA", "RHE", 46.867723],
                ["UTOPIA", "RHO", 46.135248],
                ["UTOPIA", "RIV", 97.919280],
                ["UTOPIA", "RL1", 34.303990],
                ["UTOPIA", "SRE", 0.100000],
                ["UTOPIA", "TXD", 17.790000],
            ],
        )

        pd.testing.assert_frame_equal(actual, expected)

    def test_results_read_investment_cost(self, run_model):
        """ """
        _, results_folder = run_model

        result_file = os.path.join(str(results_folder), "CapitalInvestment.csv")
        df = pd.read_csv(result_file)

        actual = (
            df.groupby(by=["REGION", "TECHNOLOGY"], as_index=False)
            .sum()
            .drop(columns="YEAR")
        )

        expected = pd.DataFrame(
            columns=["REGION", "TECHNOLOGY", "VALUE"],
            data=[
                ["UTOPIA", "E01", 2845.536735],
                ["UTOPIA", "E31", 330.000000],
                ["UTOPIA", "RHE", 4218.095050],
                ["UTOPIA", "RHO", 4613.524752],
                ["UTOPIA", "SRE", 10.000000],
                ["UTOPIA", "TXD", 18572.760000],
            ],
        )

        pd.testing.assert_frame_equal(actual, expected)

    def test_results_read_varom(self, run_model):
        """ """
        _, results_folder = run_model

        result_file = os.path.join(
            str(results_folder), "AnnualVariableOperatingCost.csv"
        )
        df = pd.read_csv(result_file)

        actual = (
            df.groupby(by=["REGION", "TECHNOLOGY"], as_index=False)
            .sum()
            .drop(columns="YEAR")
        )

        expected = pd.DataFrame(
            columns=["REGION", "TECHNOLOGY", "VALUE"],
            data=[
                ["UTOPIA", "E01", 90.471708],
                ["UTOPIA", "E31", 0.000310],
                ["UTOPIA", "E51", 0.000563],
                ["UTOPIA", "IMPDSL1", 10618.931276],
                ["UTOPIA", "IMPHCO1", 1884.827246],
                ["UTOPIA", "RHE", 0.002048],
                ["UTOPIA", "RHO", 0.006237],
                ["UTOPIA", "RIV", 0.000968],
                ["UTOPIA", "RL1", 0.001841],
                ["UTOPIA", "TXD", 0.001709],
            ],
        )

        pd.testing.assert_frame_equal(actual, expected, check_exact=False, rtol=1e-3)

    def test_results_emissions(self, run_model):
        """ """
        _, results_folder = run_model

        result_file = os.path.join(str(results_folder), "AnnualEmissions.csv")
        df = pd.read_csv(result_file)

        actual = (
            df.groupby(by=["REGION", "EMISSION"], as_index=False)
            .sum()
            .drop(columns="YEAR")
        )

        expected = pd.DataFrame(
            columns=["REGION", "EMISSION", "VALUE"],
            data=[["UTOPIA", "CO2", 163.516797], ["UTOPIA", "NOX", 170.895000]],
        )

        pd.testing.assert_frame_equal(actual, expected)

    def test_total_tech_model_period_activity(self, run_model):
        """ """

        _, results_folder = run_model

        result_file = os.path.join(
            str(results_folder), "TotalTechnologyModelPeriodActivity.csv"
        )
        actual = pd.read_csv(result_file)

        columns = ["REGION", "TECHNOLOGY", "VALUE"]
        data = [
            ["UTOPIA", "E01", 301.572359341649],
            ["UTOPIA", "E31", 30.98719154944],
            ["UTOPIA", "E51", 56.29176],
            ["UTOPIA", "IMPDSL1", 1061.89312756574],
            ["UTOPIA", "IMPHCO1", 942.413622942653],
            ["UTOPIA", "RHE", 204.751310891089],
            ["UTOPIA", "RHO", 623.698689108911],
            ["UTOPIA", "RL1", 184.1],
            ["UTOPIA", "TXD", 170.895],
            ["UTOPIA", "RIV", 96.8349735920001],
        ]

        expected = pd.DataFrame(
            columns=columns,
            data=data,
        )

        pd.testing.assert_frame_equal(actual, expected)

    @pytest.mark.skip(reason="no way of currently testing this")
    def test_results_rate_of_production(self, run_model):
        """REGION,TIMESLICE,TECHNOLOGY,FUEL,YEAR,VALUE"""
        _, results_folder = run_model

        result_file = os.path.join(
            str(results_folder), "RateOfProductionByTechnology.csv"
        )
        df = pd.read_csv(result_file)

        actual = (
            df.groupby(by=["REGION", "TIMESLICE", "TECHNOLOGY", "FUEL"], as_index=False)
            .sum()
            .drop(columns="YEAR")
        )

        expected = pd.DataFrame(
            columns=["REGION", "TIMESLICE", "TECHNOLOGY", "FUEL", "VALUE"],
            data=[["UTOPIA", "WS", "TECH", "FUEL", 163.516797]],
        )

        pd.testing.assert_frame_equal(actual, expected)


LOWER_LIMITS = pytest.mark.parametrize(
    "limits",
    [
        "param TotalTechnologyAnnualActivityLowerLimit default 0 := R1 IDLE 2020 10;\n"
        "param TotalTechnologyModelPeriodActivityLowerLimit default 0 := ;\n",
        "param TotalTechnologyAnnualActivityLowerLimit default 0 := ;\n"
        "param TotalTechnologyModelPeriodActivityLowerLimit default 0 := R1 IDLE 10;\n",
    ],
    ids=["annual", "model-period"],
)


def run_with_limits(
    formulation: str, data_name: str, limits: str, tmpdir, get_folder: str
) -> str:
    tmpdir.mkdir("results")
    os.chdir(tmpdir)
    limits_file = tmpdir.join("limits.txt")
    limits_file.write(limits + "end;\n")
    model_file = os.path.join(get_folder, "../src", MODEL_FILES[formulation])
    data_file = os.path.join(get_folder, data_name)
    arguments = ["glpsol", "-m", model_file, "-d", data_file, "-d", str(limits_file)]
    return run(arguments, capture_output=True, text=True).stdout


@pytest.mark.parametrize("formulation", MODEL_FILES)
@LOWER_LIMITS
def test_activity_lower_limit_needs_mode_with_ratio(
    formulation: str, limits: str, tmpdir, get_folder: str
) -> None:
    output = run_with_limits(
        formulation, "no_ratio_mode.txt", limits, tmpdir, get_folder
    )
    assert "OPTIMAL LP SOLUTION FOUND" in output, output
    assert "obj =   4.879500365e+01" in output, output


@pytest.mark.parametrize("formulation", MODEL_FILES)
@LOWER_LIMITS
def test_activity_lower_limit_refused_without_ratio(
    formulation: str, limits: str, tmpdir, get_folder: str
) -> None:
    output = run_with_limits(
        formulation, "no_ratio_technology.txt", limits, tmpdir, get_folder
    )
    assert re.search(r"check\[R1,IDLE(,2020)?\] failed", output), output
    assert "OPTIMAL" not in output, output


# Edits applied to simplicity.txt so that storage is built and some of it
# outlives the model horizon (2040), which gives it a non-zero salvage value
STORAGE_SALVAGE_EDITS = {
    "param OperationalLifeStorage default 0 :=": "param OperationalLifeStorage default 20 :=",
    "param CapitalCostStorage default 0 :=": "param CapitalCostStorage default 100 :=",
    "param ResidualStorageCapacity default 999 :=": "param ResidualStorageCapacity default 0 :=",
    "param StorageLevelStart default 0 :=": "param StorageLevelStart default 1 :=",
}


@fixture(scope="module")
def storage_salvage_data(tmp_path_factory) -> str:
    """Writes a copy of simplicity.txt in which storage has a non-zero salvage value

    Each edit in ``STORAGE_SALVAGE_EDITS`` is needed; without any one of them
    salvage stays at zero and the objective does not depend on its sign:

    - ``OperationalLifeStorage`` 20: storage built late can outlive the 2040
      horizon, so ``SI7``/``SI8`` apply instead of ``SI6`` (which fixes salvage at 0)
    - ``CapitalCostStorage`` 100: salvage is a share of capital cost
    - ``ResidualStorageCapacity`` 0: the model must build new storage
    - ``StorageLevelStart`` 1: storage cannot be charged in simplicity, so a
      starting level is what forces capacity to be held. The model builds
      1 unit in 2014 and again in 2034, and the 2034 unit has salvage value

    The storage never charges or discharges, so this is a test case, not a
    realistic model.
    """
    folder = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(folder, "simplicity.txt")) as f:
        data = f.read()
    for old, new in STORAGE_SALVAGE_EDITS.items():
        assert data.count(old) == 1, f"Expected exactly one '{old}' in simplicity.txt"
        data = data.replace(old, new)
    data_file = tmp_path_factory.mktemp("data") / "simplicity_storage_salvage.txt"
    data_file.write_text(data)
    return str(data_file)


@pytest.mark.parametrize("formulation", MODEL_FILES)
def test_storage_salvage_value_past_horizon(
    formulation, storage_salvage_data, tmpdir, get_folder
):
    """Storage whose operational life extends past the model horizon must be
    credited with its salvage value consistently across the long, short and
    fast formulations (see issue #106)
    """
    model_file = os.path.join(get_folder, "../src", MODEL_FILES[formulation])
    tmpdir.mkdir("results")
    output = run(
        ["glpsol", "-m", model_file, "-d", storage_salvage_data],
        capture_output=True,
        text=True,
        cwd=str(tmpdir),
    )
    try:
        assert "OPTIMAL LP SOLUTION FOUND" in output.stdout
    except AssertionError as ex:
        raise AssertionError(str(ex), output)

    objectives = re.findall(r"obj =\s+(\S+)", output.stdout)
    assert objectives, output.stdout
    assert float(objectives[-1]) == pytest.approx(4601.468813, rel=1e-6)
