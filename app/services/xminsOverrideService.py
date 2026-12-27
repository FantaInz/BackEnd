import logging
import math


logger = logging.getLogger("uvicorn.error")


def _forecast_value(values, index):
    try:
        value = float(values[index])
    except (IndexError, KeyError, TypeError, ValueError):
        try:
            value = float(values)
        except (TypeError, ValueError):
            return None
    return value if math.isfinite(value) else None


def _fallback_points_for_player(df, player_id, gameweek_index):
    player_rows = df[df["id"] == player_id]
    if player_rows.empty:
        return None
    player = player_rows.iloc[0]
    player_forecasts = list(player["expectedPoints"])
    nearby_forecasts = []
    for index in range(len(player_forecasts)):
        if index == gameweek_index:
            continue
        value = _forecast_value(player_forecasts, index)
        if value is not None and value > 0:
            nearby_forecasts.append((abs(index - gameweek_index), value))
    if nearby_forecasts:
        return min(nearby_forecasts, key=lambda item: item[0])[1]

    peer_frame = df[df["id"] != player_id]
    if "position" in df.columns and player.get("position") is not None:
        same_position = peer_frame[
            peer_frame["position"] == player["position"]
        ]
    else:
        same_position = peer_frame

    if "price" in df.columns and player.get("price") is not None:
        similar_price = same_position[
            (same_position["price"] - player["price"]).abs() <= 10
        ]
    else:
        similar_price = same_position

    for candidates in (similar_price, same_position, peer_frame):
        estimates = [
            value
            for forecasts in candidates["expectedPoints"]
            if (value := _forecast_value(forecasts, gameweek_index)) is not None
            and value > 0
        ]
        if estimates:
            return sum(estimates) / len(estimates)

    if "points" in df.columns and player.get("points") is not None:
        historical_points = [
            normalized_value
            for raw_value in player.get("points", [])
            if (normalized_value := _forecast_value([raw_value], 0)) is not None
            and normalized_value > 0
        ]
        if historical_points:
            return sum(historical_points) / len(historical_points)

    return None


def apply_xmins_overrides(
    df,
    overrides,
    start_gw,
    weeks,
    fallback_df=None,
    include_override_flag=False,
    gameweek_offset=0,
):
    if not overrides or "expectedPoints" not in df.columns:
        return df

    adjusted_df = df.copy()
    fallback_df = fallback_df if fallback_df is not None else adjusted_df
    player_rows = {
        int(player_id): row for row, player_id in enumerate(adjusted_df.id)
    }
    if include_override_flag:
        adjusted_df["has_xmins_override"] = False

    for override in overrides:
        row = player_rows.get(override.player_id)
        if row is None:
            continue

        forecasts = list(adjusted_df.iloc[row]["expectedPoints"])
        first_prediction_index = gameweek_offset
        last_offset = (
            weeks
            if override.scope == "all_gws"
            else min(1, weeks)
        )
        for offset in range(last_offset):
            prediction_index = first_prediction_index + offset
            if prediction_index >= len(forecasts):
                continue

            if override.override_mins == 0:
                forecasts[prediction_index] = 0.0
                continue

            points_without_xmins = None
            if "expectedPointsWithoutXMins" in adjusted_df.columns:
                points_without_xmins = _forecast_value(
                    adjusted_df.iloc[row]["expectedPointsWithoutXMins"],
                    prediction_index,
                )
            if points_without_xmins is not None and points_without_xmins > 0:
                forecasts[prediction_index] = (
                    points_without_xmins * override.override_mins / 90.0
                )
                continue

            points_if_90 = None
            for column in ("pts_if_90", "without_xmins"):
                if column in adjusted_df.columns:
                    points_if_90 = _forecast_value(
                        adjusted_df.iloc[row][column], prediction_index
                    )
                    if points_if_90 is not None:
                        break
            if points_if_90 is not None:
                forecasts[prediction_index] = (
                    points_if_90 * override.override_mins / 90.0
                )
                continue

            base_points = _forecast_value(forecasts, prediction_index) or 0.0
            if base_points > 0:
                if "xMins" in adjusted_df.columns:
                    base_mins = _forecast_value(
                        adjusted_df.iloc[row]["xMins"], prediction_index
                    )
                elif "availability" in adjusted_df.columns:
                    base_mins = (
                        float(adjusted_df.iloc[row]["availability"]) * 0.9
                    )
                else:
                    base_mins = 90.0
                safe_base_mins = max(base_mins or 0.0, 15.0)
                forecasts[prediction_index] = base_points * min(
                    override.override_mins / safe_base_mins, 6.0
                )
                continue

            fallback_points = _fallback_points_for_player(
                fallback_df, override.player_id, prediction_index
            )
            if fallback_points is None:
                logger.warning(
                    "No non-zero prediction baseline is available for player %s "
                    "in GW%s; xMins override cannot produce expected points",
                    override.player_id,
                    start_gw + offset,
                )
                forecasts[prediction_index] = 0.0
            else:
                forecasts[prediction_index] = (
                    fallback_points * override.override_mins / 90.0
                )

        adjusted_df.at[
            adjusted_df.index[row], "expectedPoints"
        ] = forecasts
        if include_override_flag:
            adjusted_df.at[
                adjusted_df.index[row], "has_xmins_override"
            ] = True

    return adjusted_df
