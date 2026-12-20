"""Tests for the spatial logic used in the dbt models (DuckDB spatial, EPSG:25833)."""

import duckdb
import pytest


@pytest.fixture
def con():
    connection = duckdb.connect()
    connection.execute("install spatial")
    connection.execute("load spatial")
    yield connection
    connection.close()


def test_transform_keeps_lon_lat_order(con):
    """Brandenburg Gate (lon 13.3777, lat 52.5163) must land near x=389,900 / y=5,819,600."""
    x, y = con.execute("""
        select st_x(p), st_y(p) from (
            select st_transform(st_point(13.3777, 52.5163), 'EPSG:4326', 'EPSG:25833', always_xy := true) as p
        )
    """).fetchone()
    assert x == pytest.approx(389_900, abs=300)
    assert y == pytest.approx(5_819_600, abs=300)


def test_point_in_exactly_one_polygon(con):
    """Two neighbouring squares: a point in the first matches only the first; one outside matches none."""
    con.execute("""
        create table areas as
        select 'A' as area_id, st_geomfromtext('POLYGON((0 0, 1000 0, 1000 1000, 0 1000, 0 0))') as geom
        union all
        select 'B', st_geomfromtext('POLYGON((1000 0, 2000 0, 2000 1000, 1000 1000, 1000 0))')
    """)
    con.execute("""
        create table points as
        select 'p_in_a' as id, st_point(500, 500) as geom
        union all select 'p_outside', st_point(5000, 5000)
    """)
    rows = dict(con.execute("""
        select p.id, count(a.area_id)
        from points p left join areas a on st_within(p.geom, a.geom)
        group by p.id
    """).fetchall())
    assert rows == {"p_in_a": 1, "p_outside": 0}


def test_coverage_share_of_one_circle(con):
    """One 300 m circle fully inside a 1 km² square covers about pi*0.3² = 0.283 of it."""
    share = con.execute("""
        select st_area(st_intersection(
                   st_geomfromtext('POLYGON((0 0, 1000 0, 1000 1000, 0 1000, 0 0))'),
                   st_buffer(st_point(500, 500), 300)))
               / 1e6
    """).fetchone()[0]
    assert share == pytest.approx(0.283, abs=0.005)
    assert 0 <= share <= 1


def test_length_weighted_traffic(con):
    """A 2 km road with 10,000 vehicles/day, half inside a 1 km square, gives 10,000 vehicle-km per day."""
    vkm = con.execute("""
        select st_length(st_intersection(
                   st_geomfromtext('LINESTRING(-500 500, 1500 500)'),
                   st_geomfromtext('POLYGON((0 0, 1000 0, 1000 1000, 0 1000, 0 0))'))) / 1000 * 10000
    """).fetchone()[0]
    assert vkm == pytest.approx(10_000)
