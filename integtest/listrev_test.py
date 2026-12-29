import pytest
import os
import re
import urllib.request
import copy

import integrationtest.log_file_checks as log_file_checks
import integrationtest.data_classes as data_classes
import integrationtest.utility_functions as utility_functions
from integrationtest.verbosity_helper import IntegtestVerbosityLevels

import functools

print = functools.partial(print, flush=True)  # always flush print() output

pytest_plugins = "integrationtest.integrationtest_drunc"

# Values that help determine the running conditions
run_duration = 20  # seconds

# Default values for validation parameters
check_for_logfile_errors = True
expected_event_count = run_duration * 100
expected_event_count_tolerance = expected_event_count / 20

excluded_substring_map = {
    "-controller": [
        "ERROR.*Broadcast:.*Propagating take_control to children",
        "ERROR.*Broadcast:.*Propagating describe to children",
        "WARNING.*Broadcast:.*There is no broadcasting service!",
        "Worker with pid \\d+ was terminated due to signal",
    ],
    "local-connection-server": [
        "errorlog: -",
        "Worker with pid \\d+ was terminated due to signal",
    ],
    "listrev": ["connect: Connection refused"],
}


def maximum_parallelism():
    maxp = int(os.cpu_count() / 10)
    print(min(maxp, len(confgen_arguments)))


# The arguments to pass to the config generator, excluding the json
# output directory (the test framework handles that)

common_config_obj = data_classes.integtest_params_for_predefined_dunedaq_config()
common_config_obj.config_session_name = "lr-session"

single_app_conf = copy.deepcopy(common_config_obj)
single_app_conf.predefined_config_db = (
    os.path.dirname(__file__) + "/../config/lrSession-singleapp.data.xml"
)
single_app_conf.daq_session_name = "lr-single-app"
v_conf = copy.deepcopy(common_config_obj)
v_conf.predefined_config_db = (
    os.path.dirname(__file__) + "/../config/lrSession-v.data.xml"
)
v_conf.daq_session_name = "lr-separate-verifier"
g_conf = copy.deepcopy(common_config_obj)
g_conf.predefined_config_db = (
    os.path.dirname(__file__) + "/../config/lrSession-g.data.xml"
)
g_conf.daq_session_name = "lr-separate-generator"
r_conf = copy.deepcopy(common_config_obj)
r_conf.predefined_config_db = (
    os.path.dirname(__file__) + "/../config/lrSession-r.data.xml"
)
r_conf.daq_session_name = "lr-separate-reverser"
separate_conf = copy.deepcopy(common_config_obj)
separate_conf.predefined_config_db = (
    os.path.dirname(__file__) + "/../config/lrSession-separate.data.xml"
)
separate_conf.daq_session_name = "lr-independent-apps"
multigen_conf = copy.deepcopy(common_config_obj)
multigen_conf.predefined_config_db = (
    os.path.dirname(__file__) + "/../config/lrSession-gg.data.xml"
)
multigen_conf.daq_session_name = "lr-multiple-generator"
multigen_conf.config_substitutions.append(
    data_classes.attribute_substitution(        # Extend the request timeout for all ListReversers
        obj_class="ListReverser",               # so that any temporary slowness caused by running
        updates={"request_timeout_ms": "2500"}, # tests in parallel doesn't cause a problem.
    )
)

large_conf = copy.deepcopy(common_config_obj)
large_conf.predefined_config_db = (
    os.path.dirname(__file__) + "/../config/lrSession.data.xml"
)
large_conf.daq_session_name = "lr-large-system"
large_conf.config_substitutions.append(
    data_classes.attribute_substitution(        # Extend the request timeout for all ListReversers
        obj_class="ListReverser",               # so that any temporary slowness caused by running
        updates={"request_timeout_ms": "2500"}, # tests in parallel doesn't cause a problem.
    )
)

confgen_arguments = {
    "Single App": single_app_conf,
    "Separate Verifier": v_conf,
    "Separate Generator": g_conf,
    "Separate Reverser": r_conf,
    "Independent Apps": separate_conf,
    "Multiple Generators": multigen_conf,
    "Large System": large_conf,
}
# The commands to run in dunerc, as a list
dunerc_command_list = (
    "boot wait 5 conf wait 1 start wait ".split()
    + [str(run_duration)]
    + "drain-dataflow stop-trigger-sources stop wait 1 scrap terminate".split()
)

# The tests themselves


def test_all_aspects(run_dunerc, caplog):
    check_dunerc_success(run_dunerc, caplog)
    check_log_files(run_dunerc)


def check_dunerc_success(run_dunerc, caplog):
    # check for run control success, problems during pytest setup, etc.
    utility_functions.basic_checks(run_dunerc, caplog, print_test_name=True)


def check_log_files(run_dunerc):
    current_test = os.environ.get("PYTEST_CURRENT_TEST")

    if check_for_logfile_errors:
        # Check that there are no warnings or errors in the log files
        assert log_file_checks.logs_are_error_free(
            run_dunerc.log_files,
            excluded_substring_map=excluded_substring_map,
            verbosity_helper=run_dunerc.verbosity_helper,
        )

    # Exiting do_stop() method, generated 2081 lists, and sent 2081 list messages DAQModule: rdlg0
    generator_generated = 0
    generator_sent = 0
    # Exiting do_stop() method, received 2081 request messages, sent 2081, received 2081 lists, and sent 2081 reversed list messages DAQModule: lr0
    reverser_received = 0
    reverser_sent = 0
    # Exiting do_stop() method, received 2081 reversed list messages, compared 2081 reversed lists to their original data, and found 0 mismatches.  DAQModule: lrv
    validator_received = 0
    validator_received_reversed = 0
    validator_errors = 999

    for idx in range(len(run_dunerc.log_files)):
        for line in open(run_dunerc.log_files[idx], errors="ignore").readlines():
            if "Exiting do_stop" in line:
                if "RandomDataListGenerator" in line:
                    m = re.search(
                        "generated ([0-9]+) lists, and sent ([0-9]+) list messages",
                        line,
                    )
                    generator_generated = int(m.group(1))
                    generator_sent = int(m.group(2))
                if "ListReverser" in line:
                    m = re.search(
                        "received ([0-9]+) request messages, sent ([0-9]+), received ([0-9]+) lists, and sent ([0-9]+) reversed list messages",
                        line,
                    )
                    reverser_received = int(m.group(3))
                    reverser_sent = int(m.group(4))
                if "ReversedListValidator" in line:
                    m = re.search(
                        "received ([0-9]+) reversed list messages, compared ([0-9]+) reversed lists to their original data, and found ([0-9]+) mismatches.",
                        line,
                    )
                    validator_received = int(m.group(2))
                    validator_received_reversed = int(m.group(1))
                    validator_errors = int(m.group(3))

    number_of_generators = 1
    number_of_reversers = 1
    if "Multiple" in current_test:
        number_of_generators = 2
    if "Large" in current_test:
        number_of_generators = 3
        number_of_reversers = 2

    do_verbose_printout = run_dunerc.verbosity_helper.compare_level(
        IntegtestVerbosityLevels.drunc_transitions
    )
    if do_verbose_printout:
        print()

    if do_verbose_printout:
        if number_of_generators > 1:
            print(
                f"Checking number of lists generated by 1 of {number_of_generators} generators: {expected_event_count - expected_event_count_tolerance} <= {generator_generated} <= {expected_event_count + expected_event_count_tolerance}"
            )
        else:
            print(
                f"Checking number of generated lists: {expected_event_count - expected_event_count_tolerance} <= {generator_generated} <= {expected_event_count + expected_event_count_tolerance}"
            )
    assert (
        generator_generated >= expected_event_count - expected_event_count_tolerance
        and generator_generated <= expected_event_count + expected_event_count_tolerance
    )

    if do_verbose_printout:
        if number_of_generators > 1:
            print(
                f"Checking number of lists sent by 1 of {number_of_generators} generators: {generator_sent} ~= {generator_generated}"
            )
        else:
            print(
                f"Checking number of sent lists by generator: {generator_sent} ~= {generator_generated}"
            )
    assert generator_sent >= (generator_generated * 0.995) and generator_sent <= (
        generator_generated * 1.005
    )

    expected_reverser_received = (
        generator_sent * number_of_generators / number_of_reversers
    )
    if do_verbose_printout:
        if number_of_reversers > 1:
            print(
                f"Checking number of lists received by 1 of {number_of_reversers} reversers: {reverser_received} ~= {expected_reverser_received}"
            )
        else:
            print(
                f"Checking number of lists received by reverser: {reverser_received} ~= {expected_reverser_received}"
            )
    assert reverser_received >= (
        expected_reverser_received * 0.995
    ) and reverser_received <= (expected_reverser_received * 1.005)

    expected_reversed_sent = generator_sent / number_of_reversers
    if do_verbose_printout:
        if number_of_reversers > 1:
            print(
                f"Checking number of reversed lists sent by 1 of {number_of_reversers} reversers: {reverser_sent} ~= {expected_reversed_sent}"
            )
        else:
            print(
                f"Checking number of reversed lists sent by reverser: {reverser_sent} ~= {expected_reversed_sent}"
            )
    assert reverser_sent >= (expected_reversed_sent * 0.995) and reverser_sent <= (
        expected_reversed_sent * 1.005
    )

    expected_validator_received = generator_sent * number_of_generators
    if do_verbose_printout:
        print(
            f"Checking number of lists received by validator: {validator_received} == {expected_validator_received}"
        )
    assert validator_received == expected_validator_received

    if do_verbose_printout:
        print(
            f"Checking number of reversed list sets received by validator: {validator_received_reversed} == {generator_sent}"
        )
    assert validator_received_reversed == generator_sent

    if do_verbose_printout:
        print(f"Checking number of validator errors is 0: {validator_errors}")
    assert validator_errors == 0

    if do_verbose_printout:
        print()
