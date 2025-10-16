# -*- coding: utf-8 -*-
# EV dataset enrichment (columns Z..BF) with realistic values.
# macOS: uses native dialogs (AppleScript/osascript) to Open/Save files (no tkinter).
# Input & output: CSV or Excel (.xlsx/.xls).
# Requirements: pandas, numpy (and openpyxl if you work with .xlsx).

import os, sys, subprocess
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd

# ---------- macOS native dialogs (no tkinter) ----------
def macos_choose_file():
    script = '''
        set f to choose file with prompt "Choose your file (CSV or Excel)" of type {"public.comma-separated-values-text","org.openxmlformats.spreadsheetml.sheet","com.microsoft.excel.xls"}
        POSIX path of f
    '''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError("No input file selected.")
    return r.stdout.strip()

def macos_choose_save(default_name="output_enriched.csv"):
    script = f'''
        set f to choose file name with prompt "Choose where to save (CSV or Excel)" default name "{default_name}"
        POSIX path of f
    '''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError("No output file selected.")
    return r.stdout.strip()

def load_df(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(path)
    elif ext in (".xlsx", ".xls"):
        try:
            return pd.read_excel(path)
        except Exception as e:
            raise RuntimeError("For Excel, install openpyxl:  pip install openpyxl\n" + str(e))
    else:
        raise RuntimeError("Unsupported extension. Use .csv, .xlsx or .xls")

def save_df(df, path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df.to_csv(path, index=False)
    elif ext in (".xlsx", ".xls"):
        try:
            df.to_excel(path, index=False)
        except Exception as e:
            alt = os.path.splitext(path)[0] + ".csv"
            df.to_csv(alt, index=False)
            raise RuntimeError(f"Could not save Excel (openpyxl?). Saved as CSV instead: {alt}\n{e}")
    else:
        # if no extension, default to CSV
        df.to_csv(path + ".csv", index=False)

# ---------- Realistic constants & helpers ----------
NOW = datetime.now(timezone.utc)
CURRENT_YEAR = NOW.year
RNG = np.random.default_rng(42)

AVG_GAS_PRICE = 3.80
AVG_ELEC_PRICE = 0.14
BASELINE_MPG  = 28.0
ANNUAL_MILES  = 12000
LEVEL2_POWER_KW = 7.2

STATE_TO_REGION = {
    "CT":"Northeast","ME":"Northeast","MA":"Northeast","NH":"Northeast","RI":"Northeast","VT":"Northeast",
    "NJ":"Northeast","NY":"Northeast","PA":"Northeast",
    "IL":"Midwest","IN":"Midwest","MI":"Midwest","OH":"Midwest","WI":"Midwest","IA":"Midwest","KS":"Midwest",
    "MN":"Midwest","MO":"Midwest","NE":"Midwest","ND":"Midwest","SD":"Midwest",
    "DE":"South","FL":"South","GA":"South","MD":"South","NC":"South","SC":"South","VA":"South","DC":"South","WV":"South",
    "AL":"South","KY":"South","MS":"South","TN":"South","AR":"South","LA":"South","OK":"South","TX":"South",
    "AZ":"West","CO":"West","ID":"West","MT":"West","NV":"West","NM":"West","UT":"West","WY":"West",
    "AK":"West","CA":"West","HI":"West","OR":"West","WA":"West",
}

def _pick_engine_type(ev_type_s: pd.Series):
    out = np.full(len(ev_type_s), "BEV", dtype=object)
    mask = ev_type_s.astype(str).fillna("").str.lower().to_numpy(dtype=str)
    out[np.char.find(mask, "plug-in")>=0] = "PHEV"
    out[np.char.find(mask, "phev")>=0] = "PHEV"
    out[np.char.find(mask, "battery")>=0] = "BEV"
    out[np.char.find(mask, "bev")>=0] = "BEV"
    return out

def _efficiency(make: pd.Series, model: pd.Series, year: pd.Series):
    n = len(year)
    base = np.full(n, 3.2, dtype=float)
    base += np.clip((year.fillna(CURRENT_YEAR).astype(int) - 2015) * 0.05, 0, 0.6)
    mk = make.astype(str).fillna("").str.lower().to_numpy(dtype=str)
    adj = np.zeros(n, dtype=float)
    for b in ["tesla","hyundai","kia","chevrolet","nissan","toyota","vw","volkswagen"]:
        adj += np.where(np.char.find(mk, b)>=0, 0.2, 0.0)
    for b in ["rivian","gmc","ford","ram","hummer"]:
        adj += np.where(np.char.find(mk, b)>=0, -0.3, 0.0)
    eff = RNG.normal(base+adj, 0.25, size=n)
    return np.clip(eff, 2.2, 4.6)

def _battery_kwh(electric_range: pd.Series, eff: np.ndarray, engine_type: np.ndarray):
    n = len(electric_range)
    out = np.empty(n, dtype=float)
    rng_ok = (~electric_range.isna()) & (electric_range.astype(float) > 0)
    out[rng_ok] = (electric_range[rng_ok].astype(float) / np.maximum(eff[rng_ok], 0.1)) / 0.92
    no = ~rng_ok
    bev = (engine_type == "BEV") & no
    phev = (engine_type == "PHEV") & no
    out[bev]  = RNG.normal(70, 12, bev.sum())
    out[phev] = RNG.normal(15, 4, phev.sum())
    out[no]   = np.clip(out[no], 7, 120)
    return np.clip(out, 7, 150)

def _charging_time_hours(kwh: np.ndarray):
    hours = (kwh / LEVEL2_POWER_KW) * 1.1
    hours[np.isnan(hours)] = RNG.normal(7.0, 1.0, np.isnan(hours).sum())
    return np.clip(hours, 1.5, 18.0)

def _guess_transmission(engine_type: np.ndarray):
    return np.where(engine_type=="BEV","Single-speed","Automatic")

def _guess_drive(make: pd.Series, model: pd.Series):
    # Force to string before concatenation to avoid "can only concatenate str (not 'int') to str"
    s = (make.astype(str).fillna("") + " " + model.astype(str).fillna("")).str.lower().to_numpy(dtype=str)
    awd_tokens = np.array(["awd","quattro","dual motor","y long range","model x","rivian","volvo xc","id.4 awd","macan"], dtype=object)
    is_awd = np.zeros(len(s), dtype=bool)
    for t in awd_tokens:
        is_awd |= (np.char.find(s, t) >= 0)
    rand = RNG.random(len(s))
    base = np.where(rand < 0.55, "FWD", "RWD")
    base[is_awd] = "AWD"
    return base

def _co2(engine_type: np.ndarray):
    out = np.zeros(len(engine_type), dtype=float)
    phev = (engine_type=="PHEV")
    out[phev] = RNG.normal(50, 10, phev.sum())
    return np.round(out, 1)

def _horsepower(engine_type: np.ndarray, kwh: np.ndarray, make: pd.Series):
    base = np.where(engine_type=="PHEV", 180.0, 240.0) + (kwh - 60.0)*2.0
    perf = make.astype(str).fillna("").str.lower().str.contains("performance").to_numpy()
    base[perf] += 80.0
    hp = RNG.normal(base, 40.0, size=len(base))
    return np.clip(np.rint(hp), 120, 800).astype(int)

def _torque_nm(hp: np.ndarray, engine_type: np.ndarray):
    nm = np.where(engine_type=="BEV", hp*1.6, hp*1.3).astype(float)
    nm = RNG.normal(nm, 60.0, size=len(nm))
    return np.clip(np.rint(nm), 150, 1200).astype(int)

def _weight_kg(kwh: np.ndarray, engine_type: np.ndarray):
    base = np.where(engine_type=="PHEV", 1500.0, 1750.0)
    kg = base + (kwh * 12.0) + RNG.normal(0, 120, size=len(kwh))
    return np.clip(np.rint(kg), 1300, 3200).astype(int)

def _incentive_eligible(year: pd.Series, msrp: pd.Series, engine_type: np.ndarray):
    year = year.fillna(CURRENT_YEAR).astype(int)
    cond = (engine_type=="BEV") & (year>=2020)
    msrp_ok = (msrp.fillna(0) <= 55000) | (msrp.isna())
    return (cond & msrp_ok).to_numpy()

def _tax_credit(eligible: np.ndarray):
    out = np.zeros(len(eligible), dtype=int)
    idx = np.where(eligible)[0]
    if len(idx):
        out[idx] = RNG.choice([3750,6500,7500], size=len(idx), p=[0.15,0.25,0.60])
    return out

def _resale_value(msrp: pd.Series, year: pd.Series):
    y = year.fillna(CURRENT_YEAR).astype(int)
    m = msrp.to_numpy(dtype=float)
    idx_nan = np.isnan(m) | (m<=0)
    m[idx_nan] = RNG.normal(42000, 7000, idx_nan.sum())
    age = np.maximum(CURRENT_YEAR - y.to_numpy(), 0)
    factor = np.where(age<=4, 1.0 - 0.12*age - 0.05*(age>0), 0.55*(0.90**(age-4)))
    return np.round(m * np.clip(factor, 0.18, 0.85), 2)

def _insurance_class(hp: np.ndarray, weight_kg: np.ndarray):
    score = np.zeros(len(hp), dtype=int)
    score += np.where(hp>=400, 2, np.where(hp>=250, 1, 0))
    score += np.where(weight_kg>=2200, 2, np.where(weight_kg>=1800, 1, 0))
    return np.clip(1+score, 1, 7)

def _region(state: pd.Series):
    st = state.astype(str).fillna("").str.upper().to_numpy(dtype=str)
    return np.array([STATE_TO_REGION.get(s, "West") for s in st], dtype=object)

def _urban_rural(region: np.ndarray):
    pr = {"Northeast":0.78,"Midwest":0.62,"South":0.67,"West":0.76}
    p = np.array([pr.get(r,0.70) for r in region])
    r = RNG.random(len(region))
    return np.where(r<p,"Urban","Rural")

def _stations(urban_rural: np.ndarray, region: np.ndarray):
    base_map = {"Northeast":14,"Midwest":9,"South":11,"West":16}
    base = np.array([base_map.get(r,12) for r in region], dtype=float)
    base = np.where(urban_rural=="Rural", base*0.45, base)
    x = RNG.normal(base, 3, size=len(base))
    return np.clip(np.rint(x), 0, 45).astype(int)

def _commute(urban_rural: np.ndarray, region: np.ndarray):
    tweak = {"Northeast":-1,"Midwest":0,"South":1,"West":0}
    base = np.where(urban_rural=="Urban", 11.0, 17.0)
    base += np.array([tweak.get(r,0) for r in region], dtype=float)
    x = RNG.normal(base, 2.5, size=len(base))
    return np.round(np.clip(x, 5, 30), 1)

def _income(region: np.ndarray):
    mu = {"Northeast":95000,"Midwest":78000,"South":82000,"West":98000}
    m = np.array([mu.get(r,90000) for r in region], dtype=float)
    x = RNG.normal(m, 18000, size=len(m))
    return np.clip(np.rint(x), 40000, 180000).astype(int)

def _dates(year: pd.Series):
    y = year.fillna(CURRENT_YEAR).astype(int).to_numpy()
    n = len(y)
    reg = np.empty(n, dtype=object)
    insp = np.empty(n, dtype=object)
    warr = np.empty(n, dtype=object)
    for i in range(n):
        start = datetime(y[i],1,1, tzinfo=timezone.utc)
        if start > NOW: start = datetime(CURRENT_YEAR,1,1, tzinfo=timezone.utc)
        delta = max(30, int((NOW - start).days))
        r = start + timedelta(days=int(RNG.integers(0, delta)))
        reg[i] = r.date().isoformat()
        d = int(RNG.integers(30, 730))
        insp[i] = (NOW - timedelta(days=d)).date().isoformat()
        warr[i] = datetime(y[i]+8,12,31, tzinfo=timezone.utc).date().isoformat()
    return reg, insp, warr

def _age_and_own(year: pd.Series):
    y = year.fillna(CURRENT_YEAR).astype(int).to_numpy()
    age = np.maximum(CURRENT_YEAR - y, 0).astype(float)
    own = RNG.normal(3.5, 1.2, size=len(y))
    own = np.clip(np.round(own, 1), 0.5, np.maximum(age, 0.5))
    return np.round(age,1), own

def _primary_charging(urban_rural: np.ndarray):
    p = np.where(urban_rural=="Urban", 0.72, 0.84)
    r = RNG.random(len(p))
    return np.where(r<p, "Home", np.where(r<p+0.10, "Work", "Public"))

def _energy_and_smart(n: int):
    r = RNG.random(n)
    energy = np.where(r<0.28, "Solar+Grid", "Grid")
    smart  = (RNG.random(n) < 0.62)
    return energy, smart

def _connectivity(year: pd.Series):
    y = year.fillna(CURRENT_YEAR).astype(int).to_numpy()
    out = []
    for v in y:
        feats = ["Bluetooth"]
        if v>=2016: feats.append("App control")
        if v>=2018: feats.append("OTA updates")
        if v>=2020: feats.append("Voice assistant")
        if v>=2022: feats.append("ADAS L2")
        out.append(", ".join(feats))
    return np.array(out, dtype=object)

def _annual_savings(engine_type: np.ndarray, eff: np.ndarray):
    ev_cost = (ANNUAL_MILES / np.maximum(eff, 0.1)) * AVG_ELEC_PRICE
    gas_cost = (ANNUAL_MILES / BASELINE_MPG) * AVG_GAS_PRICE
    phev = (engine_type=="PHEV")
    ev_cost[phev] = 0.55 * (ANNUAL_MILES/np.maximum(eff[phev],0.1)) * AVG_ELEC_PRICE + 0.45 * gas_cost
    return np.round(gas_cost - ev_cost, 2)

def _toc5(msrp: pd.Series, eff: np.ndarray, credit: np.ndarray, ins_class: np.ndarray, resale: np.ndarray):
    m = msrp.to_numpy(dtype=float)
    idx_nan = np.isnan(m) | (m<=0)
    m[idx_nan] = RNG.normal(42000, 7000, idx_nan.sum())
    energy_5y = 5 * (ANNUAL_MILES/np.maximum(eff,0.1)) * AVG_ELEC_PRICE
    insurance_5y = 5 * (600 + 160*(ins_class-1))
    maint_5y = RNG.normal(1800, 400, size=len(m))
    toc = m + energy_5y + insurance_5y + maint_5y - credit - resale
    return np.round(toc, 2)

TARGET_COLS = [
    "Engine_Type","Battery_Capacity_kWh","Charging_Time_hours","Fast_Charging_Compatible",
    "Transmission_Type","Drive_Type","CO2_Emissions_g_per_km","Horsepower","Torque_Nm","Weight_kg",
    "Incentive_Eligible","Tax_Credit_USD","Estimated_Annual_Savings_USD","Total_Ownership_Cost_5yr_USD",
    "Resale_Value_USD","Insurance_Class","Region","Urban_Rural","Charging_Stations_Nearby_5km",
    "Average_Commute_Distance_mi","Average_Household_Income_USD","Registration_Date","Last_Inspection_Date",
    "Warranty_Expiration_Date","Age_of_Vehicle_years","Ownership_Duration_years","Owner_Type","Fleet_Vehicle",
    "Household_EV_Count","Primary_Charging_Location","Energy_Source","Smart_Charging_Enabled",
    "Connectivity_Features","Efficiency_Score_mi_per_kWh"
]

def enrich(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    # Soft guard: force key columns to string to avoid type issues
    for col in ["Make","Model","Electric Vehicle Type","State"]:
        if col in out.columns:
            out[col] = out[col].astype(str)

    make  = out.get("Make",  pd.Series([""]*len(out)))
    model = out.get("Model", pd.Series([""]*len(out)))
    year  = out.get("Model Year", pd.Series([CURRENT_YEAR]*len(out)))
    msrp  = out.get("Base MSRP", pd.Series([np.nan]*len(out)))
    erng  = out.get("Electric Range", pd.Series([np.nan]*len(out)))
    evtyp = out.get("Electric Vehicle Type", pd.Series(["Battery Electric Vehicle (BEV)"]*len(out)))
    state = out.get("State", pd.Series([""]*len(out)))

    engine_type = _pick_engine_type(evtyp)
    eff = _efficiency(make, model, year)
    kwh = _battery_kwh(erng, eff, engine_type)
    chg = _charging_time_hours(kwh)
    fast = (engine_type=="BEV") & (year.fillna(CURRENT_YEAR).astype(int)>=2016)
    trans = _guess_transmission(engine_type)
    drive = _guess_drive(make, model)
    co2 = _co2(engine_type)
    hp = _horsepower(engine_type, kwh, make)
    tq = _torque_nm(hp, engine_type)
    wt = _weight_kg(kwh, engine_type)
    elig = _incentive_eligible(year, msrp, engine_type)
    credit = _tax_credit(elig)
    resale = _resale_value(msrp, year)
    insc = _insurance_class(hp, wt)
    region = _region(state)
    ur = _urban_rural(region)
    stations = _stations(ur, region)
    commute = _commute(ur, region)
    income = _income(region)
    reg_date, insp_date, warr_date = _dates(year)
    age, own = _age_and_own(year)
    fleet = (np.random.random(len(out)) < 0.08)
    owner_type = np.where(fleet, "Company", "Private")
    hh_count = np.clip(np.rint(RNG.normal(1.2, 0.6, size=len(out))), 1, 4).astype(int)
    pcl = _primary_charging(ur)
    energy, smart = _energy_and_smart(len(out))
    conn = _connectivity(year)
    savings = _annual_savings(engine_type, eff)
    toc5 = _toc5(msrp, eff, credit, insc, resale)

    out["Engine_Type"] = engine_type
    out["Battery_Capacity_kWh"] = np.round(kwh, 1)
    out["Charging_Time_hours"] = np.round(chg, 1)
    out["Fast_Charging_Compatible"] = fast
    out["Transmission_Type"] = trans
    out["Drive_Type"] = drive
    out["CO2_Emissions_g_per_km"] = co2
    out["Horsepower"] = hp
    out["Torque_Nm"] = tq
    out["Weight_kg"] = wt
    out["Incentive_Eligible"] = elig
    out["Tax_Credit_USD"] = credit
    out["Resale_Value_USD"] = resale
    out["Insurance_Class"] = insc
    out["Region"] = region
    out["Urban_Rural"] = ur
    out["Charging_Stations_Nearby_5km"] = stations
    out["Average_Commute_Distance_mi"] = commute
    out["Average_Household_Income_USD"] = income
    out["Registration_Date"] = reg_date
    out["Last_Inspection_Date"] = insp_date
    out["Warranty_Expiration_Date"] = warr_date
    out["Age_of_Vehicle_years"] = age
    out["Ownership_Duration_years"] = own
    out["Owner_Type"] = owner_type
    out["Fleet_Vehicle"] = fleet
    out["Household_EV_Count"] = hh_count
    out["Primary_Charging_Location"] = pcl
    out["Energy_Source"] = energy
    out["Smart_Charging_Enabled"] = smart
    out["Connectivity_Features"] = conn
    out["Efficiency_Score_mi_per_kWh"] = np.round(eff, 2)
    out["Estimated_Annual_Savings_USD"] = savings
    out["Total_Ownership_Cost_5yr_USD"] = toc5

    for c in TARGET_COLS:
        if c not in out.columns:
            out[c] = np.nan
    return out

def main():
    if sys.platform != "darwin":
        print("This native-dialog script is intended for macOS.")
        sys.exit(1)

    in_path = macos_choose_file()
    df = load_df(in_path)
    enriched = enrich(df)

    base, name = os.path.split(in_path)
    suggested = os.path.join(base, os.path.splitext(name)[0] + "_enriched.csv")
    out_path = macos_choose_save(os.path.basename(suggested))
    save_df(enriched, out_path)
    print(f"Enriched file saved to: {out_path}")

if __name__ == "__main__":
    main()
