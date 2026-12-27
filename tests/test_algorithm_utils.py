from app.models.transfer import Transfer
from psycopg.postgres import types
from app.services.algorithm.utils import (
    calculate_selling_price,
    encode_squad,
    get_decision_array,
    create_players_dataframe,
    decode_decision_array,
)
from app.models.squad import Squad,Player
import pandas as pd
import numpy as np
import pytest
from decimal import Decimal


@pytest.mark.parametrize(
    ("element", "expected"),
    [
        ({"chance_of_playing_next_round": None, "status": "a"}, 100),
        ({"chance_of_playing_next_round": None, "status": "i"}, 0),
        ({"chance_of_playing_next_round": 75, "status": "d"}, 75),
        ({"chance_of_playing_next_round": 0, "status": "s"}, 0),
    ],
)
def test_parse_availability(element, expected):
    from app.utils.player_availability import parse_availability

    assert parse_availability(element) == expected


def test_player_to_dict():
    player=Player(id=1,name="Jhon Doe",position=1,price=100,expectedPoints=[Decimal(2.1),Decimal(2.3),Decimal(3.4)]
                         ,points=[1,2,3],availability=50,team_id=1)
    playerDict=player.to_dict()
    assert playerDict["id"]==1
    assert playerDict["name"]=="Jhon Doe"
    assert playerDict["position"]==1
    assert playerDict["price"]==100
    assert playerDict["expectedPoints"]==[Decimal(2.1),Decimal(2.3),Decimal(3.4)]
    assert playerDict["availability"]==50

def test_squad_to_df():
    squad=Squad()
    squad.transfers=[]
    players=[]
    for i in range(1,5):
        player=Player(id=i,name=f"Jhon Doe{i}",position=1,price=100,expectedPoints=[Decimal(2.1),Decimal(2.3),Decimal(3.4)]
                         ,points=[1,2,3],availability=50,team_id=1)
        players.append(player)
    squad.players=players

    transfer_1=Transfer(inPlayerId=1,outPlayerId=6,inPlayerPrice=60,outPlayerPrice=100,gameWeek=1)
    transfer_2 = Transfer(inPlayerId=1, outPlayerId=6, inPlayerPrice=80, outPlayerPrice=100, gameWeek=2)
    transfer_3=Transfer(inPlayerId=3,outPlayerId=7,inPlayerPrice=120,outPlayerPrice=100,gameWeek=1)
    squad.transfers.append(transfer_1)
    squad.transfers.append(transfer_2)
    squad.transfers.append(transfer_3)
    df=create_players_dataframe(players,squad)
    print(df.iloc[0])
    assert df.iloc[0].sell_price==90
    assert df.iloc[2].sell_price==100
    assert df.shape[0]==4
    print(df.columns)
    assert "price" not in df.columns

def test_fpl_selling_price_formula():
    assert calculate_selling_price(67, 60) == 63
    assert calculate_selling_price(66, 60) == 63
    assert calculate_selling_price(66, 67) == 66


def test_latest_transfer_purchase_price_is_used():
    player=Player(id=1,name="Jhon Doe",position=1,price=67,points=[1],
                  expectedPoints=[Decimal(1)],availability=50,team_id=1)
    squad=Squad()
    squad.players=[player]
    squad.transfers=[
        Transfer(id=1,gameWeek=3,inPlayerId=1,outPlayerId=2,
                 inPlayerPrice=55,outPlayerPrice=60),
        Transfer(id=2,gameWeek=4,inPlayerId=1,outPlayerId=2,
                 inPlayerPrice=60,outPlayerPrice=65),
    ]

    df=create_players_dataframe([player],squad)
    assert df.loc[0,"sell_price"]==63


def test_wildcard_and_starting_price_purchase_prices():
    player=Player(id=1,name="Jhon Doe",position=1,price=67,points=[1],
                  expectedPoints=[Decimal(1)],availability=50,team_id=1)
    squad=Squad()
    squad.players=[player]
    squad.transfers=[]

    wildcard_df=create_players_dataframe(
        [player],squad,start_prices={1:62},wildcard_purchase_prices={1:60}
    )
    assert wildcard_df.loc[0,"sell_price"]==63

    starting_price_df=create_players_dataframe([player],squad,start_prices={1:60})
    assert starting_price_df.loc[0,"sell_price"]==63


def test_manual_selling_price_overrides_automatic_calculation():
    player=Player(id=1,name="Jhon Doe",position=1,price=67,points=[1],
                  expectedPoints=[Decimal(1)],availability=50,team_id=1)
    squad=Squad()
    squad.players=[player]
    squad.transfers=[]

    df=create_players_dataframe([player],squad,{1:62},start_prices={1:60})
    assert df.loc[0,"sell_price"]==62


def test_missing_purchase_price_falls_back_to_current_price():
    player=Player(id=1,name="Jhon Doe",position=1,price=67,points=[1],
                  expectedPoints=[Decimal(1)],availability=50,team_id=1)
    squad=Squad()
    squad.players=[player]
    squad.transfers=[]

    df=create_players_dataframe([player],squad)
    assert df.loc[0,"sell_price"]==67


def test_wildcard_purchase_price_is_fetched_only_for_added_players(monkeypatch):
    from app.repositories import playerRepository

    player=Player(id=1,name="Wildcard",position=1,price=67,points=[1],
                  expectedPoints=[Decimal(1)],availability=50,team_id=1)
    retained_player=Player(id=2,name="Retained",position=2,price=60,points=[1],
                           expectedPoints=[Decimal(1)],availability=50,team_id=1)
    transferred_player=Player(id=3,name="Transferred",position=3,price=70,points=[1],
                              expectedPoints=[Decimal(1)],availability=50,team_id=1)
    squad=Squad(id=49661,lastUpdate=5)
    squad.players=[player,retained_player,transferred_player]
    squad.transfers=[
        Transfer(gameWeek=4,inPlayerId=3,outPlayerId=4,
                 inPlayerPrice=65,outPlayerPrice=60)
    ]
    responses=[
        {"chips":[{"name":"wildcard","event":5}]},
        {"picks":[{"element":2},{"element":3}]},
        {"picks":[{"element":1},{"element":2},{"element":3}]},
        {"history":[{"round":5,"value":60}]},
    ]
    requested_urls=[]

    class MockResponse:
        def __init__(self,payload):
            self.payload=payload

        def raise_for_status(self):
            pass

        def json(self):
            return self.payload

    def mock_get(url,timeout):
        requested_urls.append(url)
        return MockResponse(responses.pop(0))

    monkeypatch.setattr(playerRepository.requests,"get",mock_get)

    prices=playerRepository.get_wildcard_purchase_prices(
        squad,manually_priced_player_ids={2}
    )

    assert prices=={1:60}
    assert requested_urls==[
        "https://fantasy.premierleague.com/api/entry/49661/history/",
        "https://fantasy.premierleague.com/api/entry/49661/event/4/picks/",
        "https://fantasy.premierleague.com/api/entry/49661/event/5/picks/",
        "https://fantasy.premierleague.com/api/element-summary/1/",
    ]


def test_player_price_sync_falls_back_to_cached_prices_on_network_error(
    monkeypatch, caplog
):
    from app.repositories import playerRepository

    def fail_request(*args, **kwargs):
        raise playerRepository.requests.ConnectionError("offline")

    monkeypatch.setattr(playerRepository.requests,"get",fail_request)

    assert playerRepository.sync_player_prices(None)=={}
    assert "using cached prices" in caplog.text


def test_player_price_sync_updates_availability_from_fpl(monkeypatch):
    from app.repositories import playerRepository

    class MockResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "elements": [
                    {
                        "id": 1,
                        "now_cost": 100,
                        "cost_change_start": 2,
                        "web_name": "Healthy",
                        "chance_of_playing_next_round": None,
                        "status": "a",
                    }
                ]
            }

    class MockScalars:
        def all(self):
            return [player]

    class MockResult:
        def scalars(self):
            return MockScalars()

    class MockSession:
        committed = False

        def execute(self, statement):
            return MockResult()

        def commit(self):
            self.committed = True

    class MockPlayer:
        id = 1
        price = 90
        web_name = None
        availability = 0

    player = MockPlayer()
    db = MockSession()
    monkeypatch.setattr(
        playerRepository.requests, "get", lambda *args, **kwargs: MockResponse()
    )

    assert playerRepository.sync_player_prices(db) == {1: 98}
    assert player.availability == 100
    assert db.committed


def test_team_encoding():
    squad=Squad()
    for i in range(1,5):
        player=Player(id=2*i,name=f"Jhon Doe{i}",position=1,price=100,expectedPoints=[Decimal(2.1),Decimal(2.3),Decimal(3.4)]
                         ,points=[1,2,3],availability=50,team_id=1)
        squad.players.append(player)
    arr=encode_squad(9,squad)
    for i in range(9):
        if i%2==1:
            assert arr[i]==1
        else:
            assert arr[i]==0
    assert sum(arr)==4


def test_decision_array_decodes_filtered_player_ids():
    class Decision:
        def __init__(self, value):
            self._value = value

        def value(self):
            return self._value

    decisions = [Decision(0), Decision(1)]

    assert decode_decision_array(decisions, 2, [16, 42]) == [42]