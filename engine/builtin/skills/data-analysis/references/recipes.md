# Recipes

## The first look
```python
import pandas as pd
df = pd.read_csv(PATH)                      # or pd.read_excel(PATH, sheet_name=None) → a dict of all sheets
print(df.shape); print(df.dtypes)
print(pd.concat([df.head(5), df.iloc[len(df)//2:len(df)//2+5]]).to_string())
print(df.isna().sum()[lambda s: s > 0])
for c in df.select_dtypes(["object", "string", "category"]):
    print(c, df[c].nunique(), df[c].value_counts(dropna=False).head(8).to_dict())
print(df.describe().T.to_string())
```

## Is this the key?
```python
key = ["shop", "month"]
print("duplicates:", df.duplicated(key).sum())
print(df[df.duplicated(key, keep=False)].sort_values(key).head(10).to_string())
```

## Numbers that came as text
```python
s = df["price"].astype("string").str.replace(r"[^\d.,\-]", "", regex=True)
df["price_num"] = pd.to_numeric(s.str.replace(",", ""), errors="coerce")
print("could not be read:", df.loc[df["price_num"].isna() & df["price"].notna(), "price"].unique()[:20])
```
With a decimal comma ("1.234,50"), remove the dots first and turn the comma into a dot.

## Dates
```python
d = pd.to_datetime(df["date"], errors="coerce", format="mixed", dayfirst=True)
print(d.min(), d.max(), "unread:", d.isna().sum())
```
Is 03/04 March or April? Look for a day above 12 in the column before you choose `dayfirst`.

## A join that says what it lost
```python
m = left.merge(right, on="id", how="left", indicator=True, validate="many_to_one")
print(len(left), "→", len(m), m["_merge"].value_counts().to_dict())
```

## Weighted mean by group
```python
g = df.dropna(subset=["rate", "people"]).groupby("region")
print((g.apply(lambda x: (x["rate"] * x["people"]).sum() / x["people"].sum(), include_groups=False)).round(3))
```

## Change between the first and the last complete period
```python
t = df.groupby("year")["amount"].sum()
months = df.groupby("year")["month"].nunique()
t = t[months == 12]
a, b = t.iloc[0], t.iloc[-1]
print(t.index[0], a, t.index[-1], b, f"{b - a:+,.0f} ({(b / a - 1) * 100:+.1f} %)")
```

## Does one group make the result?
```python
for g in df["region"].unique():
    print("without", g, round(df[df["region"] != g]["amount"].mean(), 2))
```
