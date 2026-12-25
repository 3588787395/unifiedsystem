import copy
from v2.seal.port_linter import lint_ports

BASE = {"streams": [{"name": "s", "port_family": "normal", "port_role": "normal"}],
        "bodies": [{"id": "a", "produce": [{"stream": "s", "sem": "snapshot", "direction": "out"}]},
                   {"id": "b", "subscribe": [{"stream": "s", "sem": "snapshot", "direction": "in"}]}]}

def test_valid_base():
    assert lint_ports(BASE)["ok"] is True

def test_e_port_12_unregistered_family():
    c = copy.deepcopy(BASE); c["streams"][0]["port_family"] = "unknown"
    assert "E-PORT-12" in lint_ports(c)["codes"]

def test_e_port_13_wrong_direction():
    c = copy.deepcopy(BASE); c["bodies"][1]["subscribe"][0]["direction"] = "out"
    assert "E-PORT-13" in lint_ports(c)["codes"]

def test_e_port_03_sem_mismatch():
    c = copy.deepcopy(BASE); c["bodies"][1]["subscribe"][0]["sem"] = "delta"
    assert "E-PORT-03" in lint_ports(c)["codes"]

def test_e_port_08_poolwrite_multi_writer():
    c = copy.deepcopy(BASE); c["streams"][0]["port_role"] = "poolwrite"
    c["bodies"].append({"id": "a2", "produce": [{"stream": "s", "sem": "snapshot", "direction": "out"}]})
    assert "E-PORT-08" in lint_ports(c)["codes"]

def test_e_port_15_timerin_non_unique_timer():
    c = copy.deepcopy(BASE)
    c["bodies"].append({"id": "t1", "timer_sources": True})
    c["bodies"].append({"id": "t2", "timer_sources": True})
    c["bodies"][1]["subscribe"][0]["port_role"] = "timerin"
    assert "E-PORT-15" in lint_ports(c)["codes"]

def test_e_port_16_observation_changes_backpressure():
    c = copy.deepcopy(BASE)
    c["bodies"][1]["subscribe"][0].update({"port_role": "observation", "backpressure": "block"})
    assert "E-PORT-16" in lint_ports(c)["codes"]

def test_e_port_17_crossprocess_missing_boundary():
    c = copy.deepcopy(BASE); c["streams"][0]["port_family"] = "cross_process"
    assert "E-PORT-17" in lint_ports(c)["codes"]

def test_e_port_14_bidirectional():
    c = copy.deepcopy(BASE); c["bodies"][0]["produce"][0]["direction"] = "both"
    assert "E-PORT-14" in lint_ports(c)["codes"]

def test_canonical_payload_semantics_mismatch():
    c = {"streams": [{"name": "s", "schema": "Snapshot", "payloadSemantics": "snapshot"}],
         "bodies": [{"id": "a", "produce": [{"stream": "s", "payload": "delta"}]},
                    {"id": "b", "subscribe": [{"stream": "s"}]}]}
    assert "E-PORT-03" in lint_ports(c)["codes"]

def test_timerin_zero_source_rejected():
    c = copy.deepcopy(BASE); c["bodies"][1]["subscribe"][0]["port_role"] = "timerin"
    assert "E-PORT-15" in lint_ports(c)["codes"]

def test_canonical_observation_topology_role_blocks():
    c = copy.deepcopy(BASE); c["streams"][0]["topologyRole"] = "bypass_observer"
    c["bodies"][1]["subscribe"][0]["backpressure"] = "block"
    assert "E-PORT-16" in lint_ports(c)["codes"]


def test_port_linter_uses_real_canonical_fields_not_synthetic_only():
    from v2.seal.port_linter import lint_ports
    cfg = {"streams": [{"name": "s.badfam", "portFamily": "quantum"},
                       {"name": "s.both", "direction": "both"},
                       {"name": "s.dirin", "direction": "in"},
                       {"name": "s.cross", "crossProcess": True}],
           "bodies": [{"id": "b", "produce": [{"stream": "s.dirin"}, {"stream": "s.cross"}], "subscribe": []}]}
    rep = lint_ports(cfg)
    assert not rep["ok"]
    assert {"E-PORT-12", "E-PORT-13", "E-PORT-14", "E-PORT-17"} <= set(rep["codes"])
    cfg["bodies"][0]["processBoundary"] = "container-a"
    assert "E-PORT-17" not in lint_ports(cfg)["codes"]


def test_port_linter_body_dict_ports_and_top_level_aliases():
    from v2.seal.port_linter import lint_ports
    cfg = {"streams": [{"name": "s.in", "port_direction": "in"}, {"name": "s.t", "role": "timerin"}],
           "bodies": [{"id": "b", "portType": "quantum",
                       "subscribe": {"streams": [{"stream": "s.in", "portDirection": "out"}, {"stream": "s.t"}]},
                       "produce": {"streams": [{"stream": "s.in", "port_direction": "out"}]}}]}
    rep = lint_ports(cfg)
    assert "E-PORT-12" in rep["codes"] and "E-PORT-13" in rep["codes"] and "E-PORT-15" in rep["codes"]
    assert len(rep["problems"]) >= 3
