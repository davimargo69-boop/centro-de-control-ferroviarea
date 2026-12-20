import pandas as pd

from ccf.analytics import anomalies


def _fleet(rows):
    base = {"product": "Alta Velocidad", "line": "", "nucleo": "", "origin": "A", "destination": "B",
            "next_station": "X", "lat": 40.0, "lon": -3.0, "fix_source": "gps"}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_detects_outlier_delay():
    rows = [{"train_code": str(i), "delay_min": 2, "lat": 40 + i, "next_station": f"S{i}"} for i in range(10)]
    rows.append({"train_code": "999", "delay_min": 95, "next_station": "Z"})
    alerts = anomalies.detect_train_anomalies(_fleet(rows))
    assert [a.trains for a in alerts] == [["999"]]
    assert alerts[0].severity == "crítica"


def test_detects_propagation():
    rows = [{"train_code": str(i), "delay_min": 25, "next_station": "Atocha"} for i in range(4)]
    alerts = anomalies.detect_propagation(_fleet(rows))
    assert alerts and alerts[0].kind == "retraso_propagado"
    assert len(alerts[0].trains) == 4


def test_no_propagation_below_threshold():
    rows = [{"train_code": str(i), "delay_min": 25, "next_station": "Atocha"} for i in range(2)]
    assert anomalies.detect_propagation(_fleet(rows)) == []


def test_incident_crossed_with_fleet():
    inc = pd.DataFrame([{"id": "x", "source": "Renfe", "title": "Corte C3", "text": "Corte", "kind": "bus",
                         "severity": 3, "works": True, "nucleo": "madrid", "lines": ["C3"], "stations": [],
                         "segments": ["A – B"], "first_seen": None, "lat": 40.0, "lon": -3.7}])
    fleet = _fleet([{"train_code": str(i), "delay_min": 0, "line": "C3", "nucleo": "madrid"} for i in range(6)])
    alerts = anomalies.detect_incident_impact(inc, fleet)
    assert alerts[0].severity == "crítica"
    assert len(alerts[0].trains) == 6
