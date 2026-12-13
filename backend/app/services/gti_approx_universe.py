"""GTI reference suitability on the shared account-specific discovered universe.

The current reference is validated only for the NIFTY spot/futures-volume
adapter. Other selected instruments are explicitly unsupported, not silently
traded or replaced. Current discovery never proves historical membership.
"""
from datetime import datetime
from fastapi import HTTPException
from app.engines.gti_approx import IST
from app.services import strategy_universe_config as config_store, stepup_signals
from app.services.strategy_universe import selected_keys, fingerprint, revision, family_name, scanner_exclusion

def suitability(catalog, config, coverage):
    selected=selected_keys(catalog,config)
    supported=[]
    reasons={}
    unsupported=[]
    for key in sorted(selected):
        item=catalog[key]
        reason=scanner_exclusion(item,config["segments"])
        if reason is None and not (
            item["kind"]=="index" and item["exchange"]=="NSE"
            and family_name(item["symbol"])=="NIFTY"
            and any(f["exchange"]=="NFO" and f["paired_options"]
                    and family_name(f["name"])=="NIFTY" for f in item["option_families"])
            and "NFO" in config["segments"]
        ):
            reason="GTI_REFERENCE_ADAPTER_NOT_VALIDATED"
        if reason is None:
            supported.append(key)
        else:
            reasons[reason]=reasons.get(reason,0)+1
            if len(unsupported)<20:
                unsupported.append({"key":key,"reason":reason})
    return dict(
        universe_revision=revision(config), universe_fingerprint=fingerprint(catalog,selected),
        selected_count=len(selected), catalog_count=len(catalog),
        supported_keys=supported, unsupported_count=sum(reasons.values()),
        unsupported_reasons=reasons, unsupported_preview=unsupported,
        unsupported_preview_truncated=sum(reasons.values())>len(unsupported),
        unavailable_saved_keys=sorted((set(config["include"])|set(config["exclude"]))-catalog.keys()),
        unavailable_segments=sorted(k for k,v in coverage.items() if not v["available"]),
        discovery_basis="current_authenticated_broker_master_not_historical_coverage",
        capability="NIFTY_REFERENCE_ONLY", live_execution=False)

async def context(user, account_id):
    key,catalog,coverage,client,stamp=await config_store.context(user,account_id)
    config=config_store.load_config(key)
    evidence=suitability(catalog,config,coverage)
    return key,catalog,client,stamp,evidence

def require_supported(ctx):
    _,catalog,_,_,evidence=ctx
    keys=evidence["supported_keys"]
    if len(keys)!=1:
        raise HTTPException(422,"GTI requires exactly one eligible selected NIFTY reference; no fallback. See universe suitability.")
    return catalog[keys[0]]

def recheck(user,account_id,ctx):
    key,_,client,stamp,evidence=ctx
    if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
        raise HTTPException(409,"ACCOUNT_CHANGED")
    if revision(config_store.load_config(key))!=evidence["universe_revision"]:
        raise HTTPException(409,"UNIVERSE_CHANGED_RELOAD")


def capture_selection(user,account_id,ctx):
    key,catalog,_,_,evidence=ctx
    item=require_supported(ctx)
    recheck(user,account_id,ctx)
    config=config_store.load_config(key)
    if revision(config)!=evidence["universe_revision"]:
        raise HTTPException(409,"UNIVERSE_CHANGED_RELOAD")
    selected=selected_keys(catalog,config)
    return dict(universe_revision=evidence["universe_revision"],
                universe_fingerprint=evidence["universe_fingerprint"],
                reference_key=item["key"],selected_keys=sorted(selected),
                config=config,observed_at=datetime.now(IST).isoformat(),
                discovery_basis=evidence["discovery_basis"])
