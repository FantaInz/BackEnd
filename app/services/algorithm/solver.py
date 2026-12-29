import pulp
import numpy as np
import pandas as pd
import sys
from fastapi import HTTPException

from app.services.algorithm.utils import get_decision_array


class Solver:
    PLAYER_LIMITS = {1: 12, 2: 30, 3: 40, 4: 25}
    MIN_PLAYING_BENCH = 2
    PLAYING_MIN_AVAILABILITY = 75
    # A full appearance alone is worth 2 points in FPL.
    PLAYING_MIN_EXPECTED_POINTS = 2.0
    BENCH_WEIGHT = 0.05
    BENCH_SHORTFALL_PENALTY = 1000

    def __init__(
        self,
        df,
        current_squad,
        playerNum,
        budget,
        freeTransfers,
        weeks,
        currentWeek,
        planned_chips=None,
        time_limit=5,
        gap_rel=0.01,
        ft_value=1.5,
        bank_value=0.05,
        max_transfers_per_gw=None,
        strategy_mode="balanced",
        strategy_weight=0.3,
        rival_eo=None,
        excluded_teams=None,
        differential_weight=0.0,
        ml_eo=None,
    ):
        self.df=df
        self.current_squad=current_squad
        self.playerNum=playerNum
        self.budget=budget
        self.freeTransfers=freeTransfers
        self.positions = df.position.tolist()
        self.teams_ids = df.team_id.tolist()
        self.pl_teams = df.team_id.unique()
        self.weeks=weeks
        self.currentWeek=currentWeek
        self.planned_chips = planned_chips or {}
        self.time_limit = time_limit
        self.gap_rel = gap_rel
        self.ft_value = ft_value
        self.bank_value = bank_value
        self.max_transfers_per_gw = max_transfers_per_gw or {}
        self.strategy_mode = strategy_mode
        self.strategy_weight = strategy_weight
        self.rival_eo = rival_eo or {}
        self.excluded_teams = set(excluded_teams or [])
        self.differential_weight = differential_weight
        self.ml_eo = ml_eo or {}
        self.expected_points = None
        self.objective_value = None
        self._expected_points_matrix = None
        self.player_ids = df.id.tolist()
        self._original_df = df.reset_index(drop=True).copy()
        self._original_current_squad = np.asarray(current_squad).copy()

    def _differential_bonus(self, player_id):
        ownership = min(self.ml_eo.get(int(player_id), 0.0), 1.0)
        return self.differential_weight * (1.0 - ownership)

    def _filter_player_pool(self, must_have, cant_have):
        original_df = self._original_df
        current_indices = set(np.flatnonzero(self._original_current_squad))
        if len(original_df) <= 15 + sum(self.PLAYER_LIMITS.values()):
            self._original_to_pool_index = {
                index: index for index in range(len(original_df))
            }
            self.df = original_df
            self.player_ids = self.df.id.tolist()
            self.current_squad = self._original_current_squad.copy()
            self.playerNum = len(self.df)
            self.positions = self.df.position.tolist()
            self.teams_ids = self.df.team_id.tolist()
            self.pl_teams = self.df.team_id.unique()
            self._expected_points_matrix = None
            return

        protected_indices = current_indices | set(must_have)
        excluded_indices = set(cant_have)
        candidates = {position: [] for position in self.PLAYER_LIMITS}
        horizon = range(self.currentWeek, self.currentWeek + self.weeks)

        for index, player in original_df.iterrows():
            if (
                index in protected_indices
                or index in excluded_indices
                or player.team_id in self.excluded_teams
                or player.position not in candidates
            ):
                continue
            expected_points = player.expectedPoints
            score = sum(float(expected_points[week]) for week in horizon)
            score *= 1.0 + self._differential_bonus(player.id)
            candidates[player.position].append((score, int(player.id), index))

        selected_indices = set(protected_indices)
        for position, limit in self.PLAYER_LIMITS.items():
            ranked = sorted(
                candidates[position], key=lambda candidate: (-candidate[0], candidate[1])
            )
            selected_indices.update(
                index for _, _, index in ranked[:limit]
            )

        selected_indices = sorted(
            index for index in selected_indices if 0 <= index < len(original_df)
        )
        self._original_to_pool_index = {
            original_index: pool_index
            for pool_index, original_index in enumerate(selected_indices)
        }
        self.df = original_df.iloc[selected_indices].reset_index(drop=True)
        self.player_ids = self.df.id.tolist()
        self.current_squad = np.asarray(
            [self._original_current_squad[index] for index in selected_indices]
        )
        self.playerNum = len(self.df)
        self.positions = self.df.position.tolist()
        self.teams_ids = self.df.team_id.tolist()
        self.pl_teams = self.df.team_id.unique()
        self._expected_points_matrix = None

    def create_transfer_decision_arrays(self):
        free_in = get_decision_array("free_in", self.playerNum, self.weeks)
        paid_in = get_decision_array("paid_in", self.playerNum, self.weeks)
        transfer_out = get_decision_array("transfer_out", self.playerNum, self.weeks)
        transfer_in = free_in + paid_in
        return free_in, paid_in, transfer_out, transfer_in
    def create_team_decision_arrays(self):
        captain = get_decision_array("captain", self.playerNum,self.weeks)
        subs = get_decision_array("subs", self.playerNum,self.weeks)
        return  captain, subs

    def add_transfer_constrains(self,model,free_in, transfer_out, transfer_in, budget_now,week):
        in_cost = pulp.lpSum(
            transfer_in[index] * int(self.df.buy_price.iloc[index])
            for index in range(self.playerNum)
        )
        out_cost = pulp.lpSum(
            transfer_out[index] * int(self.df.sell_price.iloc[index])
            for index in range(self.playerNum)
        )
        budget_next_week = budget_now + out_cost - in_cost
        model += in_cost <= budget_now + out_cost
        return budget_next_week

    def _get_pos_limits(self,pos):
        if pos==1:
            return 1,1,2
        elif pos==2:
            return 3,5,5
        elif pos==3:
            return 3,5,5
        elif pos==4:
            return 1,3,3

    def add_positions_and_pl_teams_constrains(self,model,squad,subs,team,captain,week):
        #POSITIONS
        for pos in range(1, 5):
            low, up, sq = self._get_pos_limits(pos)
            model += (
                    sum(
                        teammate
                        for teammate, position in zip(team, self.positions)
                        if position == pos
                    )
                    >= low
            )
            model += (
                    sum(
                        teammate
                        for teammate, position in zip(team, self.positions)
                        if position == pos
                    )
                    <= up
            )
            model += (
                    sum(
                        squadmate
                        for squadmate, position in zip(squad, self.positions)
                        if position == pos
                    )
                    == sq
            )
        #TEAM
        for pl_team in self.pl_teams:
            model += (sum(selected for selected, team_id in zip(squad, self.teams_ids) if team_id == pl_team) <= 3)

        #SIZE
        model += sum(team) == 11
        model += sum(squad) == 15
        model += sum(captain) == 1

        for i in range(self.playerNum):
            model += (team[i] - captain[i]) >= 0
            model += (team[i] + subs[i]) <= 1


    def extract_expected_points(self,week):
        if self._expected_points_matrix is None:
            self._expected_points_matrix = np.asarray(
                pd.DataFrame(
                    self.df.expectedPoints.values.tolist(), index=self.df.id
                ).apply(pd.to_numeric, downcast="float")
            )
        return self._expected_points_matrix[:, week]

    def add_objective(
        self,
        captain,
        team,
        paid_in,
        subs,
        expected_points,
        bench_boost=False,
        triple_captain=False,
        hit_penalty=4,
    ):
        scoring_team = team + subs if bench_boost else team
        captain_bonus = 2 if triple_captain else 1
        penalty = sum(paid_in) * hit_penalty
        curr_obj = (
            sum(scoring_team * expected_points)
            + captain_bonus * sum(captain * expected_points)
            - penalty
        )
        return curr_obj

    def add_custom_constrains(self,model,squad,must_have,cant_have):
        for player_id in must_have:
            model += squad[self._original_to_pool_index[player_id]] == 1
        for player_id in cant_have:
            pool_index = self._original_to_pool_index.get(player_id)
            if pool_index is not None:
                model += squad[pool_index] == 0

    def add_excluded_teams_constrains(self, model, squad, transfer_in):
        for index, team_id in enumerate(self.teams_ids):
            if team_id not in self.excluded_teams:
                continue
            if self.current_squad[index]:
                # Owned players may stay, but cannot return once sold.
                model += transfer_in[index] == 0
            else:
                model += squad[index] == 0

    def add_free_transfer_constrains(
        self, model, free, available_free_transfers, week,
        preserve_free_transfers=False
    ):
        free_used = pulp.lpSum(free)
        if preserve_free_transfers:
            model += free_used == 0
        model += free_used <= available_free_transfers

        capped = pulp.LpVariable(f"ft_capped_{week}", cat="Binary")
        next_free_transfers = pulp.LpVariable(
            f"ft_end_{week}", lowBound=0, upBound=5, cat="Integer"
        )
        before_cap = available_free_transfers - free_used + 1
        model += before_cap <= 5 + capped
        model += before_cap >= 6 * capped
        model += next_free_transfers == before_cap - capped
        return next_free_transfers


    def solve(self,must_have=[],cant_have=[]):
        self._filter_player_pool(must_have, cant_have)
        current_must_have = [
            index for index in must_have
            if self.current_squad[self._original_to_pool_index[index]]
        ]
        new_must_have = [
            index for index in must_have
            if not self.current_squad[self._original_to_pool_index[index]]
        ]
        conflicting = [
            str(self.df.name.iloc[self._original_to_pool_index[index]])
            for index in new_must_have
            if self.teams_ids[self._original_to_pool_index[index]]
            in self.excluded_teams
        ]
        if conflicting:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Zawodnicy must-have należą do wykluczonych drużyn: "
                    f"{', '.join(conflicting)}. Usuń ich z must-have "
                    "lub usuń ich drużynę z wykluczonych."
                ),
            )
        first_allowed_week = 0
        if new_must_have:
            first_allowed_week = next(
                (
                    week for week in range(self.weeks)
                    if self.max_transfers_per_gw.get(self.currentWeek + week + 1) != 0
                    or self.planned_chips.get(self.currentWeek + week + 1)
                    in ("wildcard", "freehit")
                ),
                None,
            )
            if first_allowed_week is None:
                raise HTTPException(
                    status_code=400,
                    detail="Nie można dodać zawodników must-have: transfery są zablokowane w całym horyzoncie planu.",
                )
        model=pulp.LpProblem("FPL", pulp.LpMaximize)
        cum_obj=0
        (free_in_all, paid_in_all, transfer_out_all,
         transfer_in_all)=self.create_transfer_decision_arrays()
        (captain_all, subs_all)=self.create_team_decision_arrays()
        current_squad=self.current_squad
        budget=self.budget
        team_all=[]
        squad_all=[]
        free_transfers = self.freeTransfers
        strategy_obj = 0
        differential_obj = 0
        differential_bonus = np.asarray(
            [self._differential_bonus(player_id) for player_id in self.player_ids]
        )
        for week in range(self.weeks):
            gameweek = self.currentWeek + week + 1
            chip = self.planned_chips.get(gameweek)
            base_squad = current_squad
            base_budget = budget
            transfer_in =transfer_in_all[week]
            free_in =free_in_all[week]
            transfer_out =transfer_out_all[week]
            paid_in =paid_in_all[week]
            captain =captain_all[week]
            subs=subs_all[week]
            #out only of current squad
            for i in range(self.playerNum):
                model+=current_squad[i]-transfer_out[i]>=0
                model += transfer_in[i] + transfer_out[i] <= 1
            transfer_cap = self.max_transfers_per_gw.get(gameweek)
            if transfer_cap is not None and chip not in ("wildcard", "freehit"):
                model += pulp.lpSum(transfer_in) <= transfer_cap

            squad=current_squad+transfer_in-transfer_out
            squad_all.append(squad)
            team=squad-subs
            team_all.append(team)
            required = current_must_have + (
                new_must_have if week >= first_allowed_week else []
            )
            self.add_custom_constrains(model,squad,required,cant_have)
            self.add_excluded_teams_constrains(model,squad,transfer_in)
            new_budget=self.add_transfer_constrains(model,free_in,transfer_out,transfer_in,budget,week)
            expected_points = self.extract_expected_points(week+self.currentWeek)
            self.add_positions_and_pl_teams_constrains(model,squad,subs,team,captain,week)
            free_transfers = self.add_free_transfer_constrains(
                model,
                free_in,
                free_transfers,
                week,
                preserve_free_transfers=chip in ("wildcard", "freehit"),
            )
            cum_obj+=self.add_objective(
                captain,
                team,
                paid_in,
                subs,
                expected_points,
                bench_boost=chip == "bboost",
                triple_captain=chip == "3xc",
                hit_penalty=0 if chip in ("wildcard", "freehit") else 4,
            )
            if self.differential_weight > 0:
                # Kept out of cum_obj so reported points stay unweighted.
                differential_obj += self.add_objective(
                    captain,
                    team,
                    [],
                    subs,
                    expected_points * differential_bonus,
                    bench_boost=chip == "bboost",
                    triple_captain=chip == "3xc",
                )
            if self.strategy_mode != "balanced" and self.rival_eo:
                strategy_coefficients = []
                for player_index, player_id in enumerate(self.player_ids):
                    rival_eo = self.rival_eo.get(int(player_id), 0.0)
                    if self.strategy_mode == "defensive":
                        coefficient = self.strategy_weight * rival_eo
                    else:
                        coefficient = self.strategy_weight * (
                            1.0 - min(rival_eo, 1.0)
                        )
                    strategy_coefficients.append(
                        coefficient * (team[player_index] + captain[player_index])
                    )
                strategy_obj += pulp.lpSum(strategy_coefficients)

            if chip == "freehit":
                current_squad = base_squad
                budget = base_budget
            else:
                current_squad=squad
                budget=new_budget

        objective = (
            cum_obj
            + strategy_obj
            + differential_obj
            + self.ft_value * free_transfers
            + (self.bank_value / 10.0) * budget
        )
        model+=objective,"Objective"
        status = model.solve(
            pulp.PULP_CBC_CMD(
                msg=False, timeLimit=self.time_limit, gapRel=self.gap_rel
            )
        )
        self.expected_points = pulp.value(cum_obj)
        self.objective_value = pulp.value(objective)
        return status,transfer_in_all,transfer_out_all,captain_all,subs_all,team_all,squad_all,free_in_all

    def add_team_cost_constrain(self,model,squad,subs):
        model+=sum(squad * self.df.buy_price) <= self.budget

    def get_best_squad(self,week):
        model=pulp.LpProblem("FPL", pulp.LpMaximize)
        (captain_all, subs_all)=self.create_team_decision_arrays()
        squad_all=get_decision_array("squad", self.playerNum,1)
        captain=captain_all[0]
        subs=subs_all[0]
        squad=squad_all[0]
        team=squad-subs
        self.add_positions_and_pl_teams_constrains(model,squad,subs,team,captain,week)
        self.add_team_cost_constrain(model,squad,subs)
        expected_points = self.extract_expected_points(week-1)
        obj=self.add_objective(captain, team, [],subs,expected_points)

        outfield_bench = [i for i in range(self.playerNum) if self.positions[i] != 1]
        availability = self.df.availability.tolist()
        # Soft constraint: stays feasible if too few playing players exist or fit.
        shortfall = pulp.LpVariable(
            "bench_shortfall", lowBound=0, upBound=self.MIN_PLAYING_BENCH
        )
        model += (
            pulp.lpSum(
                subs[i]
                for i in outfield_bench
                if availability[i] >= self.PLAYING_MIN_AVAILABILITY
                and expected_points[i] >= self.PLAYING_MIN_EXPECTED_POINTS
            )
            + shortfall
            >= self.MIN_PLAYING_BENCH
        )
        bench_obj = pulp.lpSum(
            self.BENCH_WEIGHT * float(expected_points[i]) * subs[i]
            for i in outfield_bench
        )

        model+=obj + bench_obj - self.BENCH_SHORTFALL_PENALTY * shortfall,"Objective"
        # No relative gap: it would exceed the small bench weight.
        status = model.solve(
            pulp.PULP_CBC_CMD(msg=False, timeLimit=self.time_limit, gapRel=0)
        )
        return status,squad,team,captain,subs



