from ccf.data import cleaning, sources


def test_clean_fleet_sample():
    df = cleaning.clean_fleet(sources.load_sample("fleet_sample.json"))
    assert len(df) > 100
    assert df["id"].is_unique
    assert (df["delay_min"] >= 0).all()
    assert df["lat"].between(*cleaning.LAT_RANGE).all()


def test_clean_fleet_drops_invalid_rows():
    raw = {"trains": [
        {"id": "a", "trainCode": "1", "latitude": 40.4, "longitude": -3.7, "delayMinutes": -3},
        {"id": "a", "trainCode": "1", "latitude": 40.4, "longitude": -3.7, "delayMinutes": 5},   # duplicado
        {"id": "b", "trainCode": "2", "latitude": 0, "longitude": 0, "delayMinutes": 10},        # fuera de España
        {"id": None, "trainCode": "3", "latitude": 40, "longitude": -3},                         # sin id
        {"id": "c", "trainCode": "4", "latitude": "41.3", "longitude": "2.1", "delayMinutes": None},
    ]}
    df = cleaning.clean_fleet(raw)
    assert sorted(df["id"]) == ["a", "c"]
    assert df.set_index("id").loc["a", "delay_min"] == 5
    assert df.set_index("id").loc["c", "delay_min"] == 0


def test_delay_levels():
    assert cleaning.delay_level(0) == "en hora"
    assert cleaning.delay_level(20) == "moderado"
    assert cleaning.delay_level(45) == "alto"
    assert cleaning.delay_level(90) == "crítico"


def test_clean_incidents_sample():
    df = cleaning.clean_incidents(sources.load_sample("incidents_sample.json"))
    assert len(df) > 0
    assert df["severity"].is_monotonic_decreasing
