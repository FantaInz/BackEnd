import numpy as np
import pandas as pd
import pulp
import logging

logger = logging.getLogger("uvicorn.error")


def calculate_selling_price(now_cost, purchase_price):
    if now_cost > purchase_price:
        return purchase_price + (now_cost - purchase_price) // 2
    return now_cost


def encode_squad(playersNum,squad):
    arr=np.zeros(playersNum)
    for player in squad.players:
        arr[player.id-1]=1
    return arr

def get_decision_array(name,playersNum,weeks):
    return np.array(
        [
            [
            pulp.LpVariable(f"{name}_{i}_{j}", lowBound=0, upBound=1, cat="Integer")
            for i in range(playersNum)
            ] for j in range(weeks)
        ]
    )

def create_players_dataframe(
    players, squad, sell_prices=None, start_prices=None, wildcard_purchase_prices=None
):
    df=pd.DataFrame.from_records([d.to_dict() for d in players])
    df['buy_price']=df.price
    df['sell_price']=df.price
    player_rows = {player_id: row for row, player_id in enumerate(df.id)}
    current_squad_ids = {player.id for player in squad.players}
    sell_prices = sell_prices or {}
    start_prices = start_prices or {}
    wildcard_purchase_prices = wildcard_purchase_prices or {}
    latest_transfers = {}
    for index, transfer in enumerate(squad.transfers):
        player_id = transfer.inPlayerId
        if player_id not in current_squad_ids:
            continue
        transfer_order = (
            transfer.gameWeek,
            transfer.id if transfer.id is not None else index,
            index,
        )
        previous = latest_transfers.get(player_id)
        if previous is None or transfer_order > previous[0]:
            latest_transfers[player_id] = (transfer_order, transfer)

    for player_id in current_squad_ids:
        if player_id not in player_rows:
            continue
        row = player_rows[player_id]
        now_cost = int(df.loc[row, "price"])
        if player_id in latest_transfers:
            purchase_price = latest_transfers[player_id][1].inPlayerPrice
        elif player_id in wildcard_purchase_prices:
            purchase_price = wildcard_purchase_prices[player_id]
        elif player_id in start_prices:
            purchase_price = start_prices[player_id]
        else:
            logger.warning(
                "Purchase price is unavailable for squad player %s; using current price",
                player_id,
            )
            purchase_price = now_cost
        df.loc[row, "sell_price"] = calculate_selling_price(
            now_cost, int(purchase_price)
        )

    for player_id, sell_price in sell_prices.items():
        if player_id not in current_squad_ids:
            raise ValueError(f"Player {player_id} is not in the current squad")
        row=player_rows[player_id]
        if not 0 <= sell_price <= df.loc[row,"price"]:
            raise ValueError(f"Invalid selling price for player {player_id}")
        df.loc[row,"sell_price"]=sell_price

    df=df.drop(columns=["price"])
    return df

def decode_decision_array(decision_array, playersNum, player_ids=None):
    res=[]
    for i in range(playersNum):
        if decision_array[i].value()!=0:
            res.append(player_ids[i] if player_ids is not None else i + 1)
    return res
