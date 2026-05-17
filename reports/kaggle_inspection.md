
# Kaggle NBA-Database Inspektion (Wyatt Walsh)

_Generiert von_ `scripts/inspect_kaggle.py` — Quelle: `data/kaggle_raw/nba.sqlite`

## 1. Strukturübersicht

Format: **SQLite** (2240.7 MB)

### Tabellen

```
               name     rows
 common_player_info     3632
draft_combine_stats     1633
      draft_history     8257
               game    65698
          game_info    58053
       game_summary    58110
   inactive_players   110191
         line_score    58053
          officials    70971
        other_stats    28271
       play_by_play 13592899
             player     4815
               team       30
       team_details       27
       team_history       50
   team_info_common        0
```

### Schema der Spiele-Tabelle (`game`)

Zeilen: **65,698**, Spalten: **55**
```
                column   dtype  non_null  null
             season_id     str     65698     0
          team_id_home     str     65698     0
team_abbreviation_home     str     65698     0
        team_name_home     str     65698     0
               game_id     str     65698     0
             game_date     str     65698     0
          matchup_home     str     65698     0
               wl_home     str     65696     2
                   min   int64     65698     0
              fgm_home float64     65685    13
              fga_home float64     50251 15447
           fg_pct_home float64     50208 15490
             fg3m_home float64     52480 13218
             fg3a_home float64     47015 18683
          fg3_pct_home float64     46624 19074
              ftm_home float64     65682    16
              fta_home float64     62694  3004
           ft_pct_home float64     62689  3009
             oreb_home float64     46762 18936
             dreb_home float64     46699 18999
              reb_home float64     49969 15729
              ast_home float64     49893 15805
              stl_home float64     46849 18849
              blk_home float64     47072 18626
              tov_home float64     47014 18684
               pf_home float64     62842  2856
              pts_home float64     65698     0
       plus_minus_home   int64     65698     0
  video_available_home   int64     65698     0
          team_id_away     str     65698     0
team_abbreviation_away     str     65698     0
        team_name_away     str     65698     0
          matchup_away     str     65698     0
               wl_away     str     65696     2
              fgm_away float64     65685    13
              fga_away float64     50251 15447
           fg_pct_away float64     50209 15489
             fg3m_away float64     52480 13218
             fg3a_away float64     47015 18683
          fg3_pct_away float64     46736 18962
              ftm_away float64     65685    13
              fta_away float64     62694  3004
           ft_pct_away float64     62692  3006
             oreb_away float64     46762 18936
             dreb_away float64     46700 18998
              reb_away float64     49973 15725
              ast_away float64     49897 15801
              stl_away float64     46849 18849
              blk_away float64     47073 18625
              tov_away float64     47013 18685
               pf_away float64     62847  2851
              pts_away float64     65698     0
       plus_minus_away   int64     65698     0
  video_available_away   int64     65698     0
           season_type     str     65698     0
```

## 2. Inhaltliche Kennzahlen

- Spiele insgesamt: **65,698**
- Datumsspanne: **1946-11-01 00:00:00 → 2023-06-12 00:00:00**
- Saisons: **1946-47** … **2022-23** (77 Saisons)
- distinct Home-Teams: **97**
- distinct Away-Teams: **101**

### Verteilung Spiele pro Saison

Erste 5 Saisons:
```
 season  games
1946-47    350
1947-48    215
1948-49    380
1949-50    593
1950-51    382
```

Letzte 5 Saisons:
```
 season  games
2018-19   1314
2019-20   1143
2020-21   1216
2021-22   1384
2022-23   1386
```

Quartile: min=1, q25=380, median=997, q75=1261, max=1435

### NULL-Quoten in Pflichtfeldern

```
                column  null_count null_pct
             game_date           0    0.00%
             season_id           0    0.00%
team_abbreviation_home           0    0.00%
team_abbreviation_away           0    0.00%
              pts_home           0    0.00%
              pts_away           0    0.00%
          team_id_home           0    0.00%
          team_id_away           0    0.00%
```

## 3. Sample-Output


### 5 zufällige Spiele über Dekaden verteilt

```
   game_id           game_date season_id    season_type team_abbreviation_home team_abbreviation_away  pts_home  pts_away
0024600320 1947-03-26 00:00:00     21946 Regular Season                    WAS                    CHS     105.0      77.0
0025600174 1957-01-26 00:00:00     21956 Regular Season                    NYK                    MNL     122.0     107.0
0029700679 1998-02-05 00:00:00     21997 Regular Season                    CLE                    ATL      94.0     108.0
0021000927 2011-03-05 00:00:00     22010 Regular Season                    HOU                    IND     112.0      95.0
0022200076 2022-10-28 00:00:00     22022 Regular Season                    MIN                    LAL     111.0     102.0
```

### 5 zufällige Playoff-Spiele

```
   game_id           game_date season_id season_type team_abbreviation_home team_abbreviation_away  pts_home  pts_away
0040300221 2004-05-04 00:00:00     42003    Playoffs                    MIN                    SAC      98.0     104.0
0041200401 2013-06-06 00:00:00     42012    Playoffs                    MIA                    SAS      88.0      92.0
0049200006 1993-04-30 00:00:00     41992    Playoffs                    SEA                    UTH      99.0      85.0
0042200123 2023-04-20 00:00:00     42022    Playoffs                    BKN                    PHI      97.0     102.0
0049600017 1997-04-28 00:00:00     41996    Playoffs                    CHH                    NYK      95.0     104.0
```

### 5 Spiele mit Overtime (falls erkennbar)

```
   game_id           game_date season_id    season_type team_abbreviation_home team_abbreviation_away  pts_home  pts_away  min
0040300154 2004-04-25 00:00:00     42003       Playoffs                    HOU                    LAL      88.0      92.0  265
0020101132 2002-04-11 00:00:00     22001 Regular Season                    ORL                    NJN      99.0     101.0  265
0027200344 1973-01-12 00:00:00     21972 Regular Season                    PHL                    CLE     109.0     113.0  290
0048400171 1985-04-18 00:00:00     41984       Playoffs                    DAL                    POR     139.0     131.0  290
0021401043 2015-03-22 00:00:00     22014 Regular Season                    BOS                    DET      97.0     105.0  265
```

## 4. Mapping-Vorschlag Kaggle → Mongo-Schema

```
mongo_field          kaggle_column                                                                              transform
    game_id                game_id                                        as-is (10-stelliger nba_api-kompatibler String)
       date              game_date                                          ISO-String → datetime.date / ISO 'YYYY-MM-DD'
     season              season_id                 season_id → season-label: letzte 4 Stellen = Startjahr, Format YYYY-YY
  home_team team_abbreviation_home 3-Letter-Abbr direkt übernehmbar; team_id_home/away als optionales Extra-Feld bewahren
  away_team team_abbreviation_away 3-Letter-Abbr direkt übernehmbar; team_id_home/away als optionales Extra-Feld bewahren
 home_score               pts_home                              to int, NaN-Check (geringe Quote zu erwarten in Altdaten)
 away_score               pts_away                              to int, NaN-Check (geringe Quote zu erwarten in Altdaten)
```

## 5. Kompatibilität mit nba_api


### game_id-Format

Längenverteilung der `game_id`:
```
game_id
10    65698
```
Stichprobe: `['0022201164', '0020400266', '0020600654', '0027100038', '0020900683']`

Erwartetes nba_api-Format: 10-stellig, beginnt mit `002` (Regular Season) oder `004` (Playoffs).
- beginnt mit `002`: **60,192** Spiele
- beginnt mit `004`: **3,842** Spiele
- andere Präfixe: **1,664** (Pre-Season, All-Star, etc.)

### Team-Kodierung

Vorhandene Team-Spalten:
```
team_abbreviation_away
team_abbreviation_home
team_id_away
team_id_home
```
- distinct Home-Abbr.: **97** (Beispiele: ['ALB', 'AND', 'ATL', 'BAL', 'BAR', 'BKN', 'BLT', 'BOM'])
- Format: 3-Letter-Code (z. B. `LAL`, `BOS`) — identisch zu nba_api-Boxscore-Output → **keine Transformation nötig**.
- `team_id_home` Beispiele: [np.int64(1610610035), np.int64(1610610034), np.int64(1610610032), np.int64(1610610025), np.int64(1610610028)] (numerische NBA-Team-IDs, 10-stellig).
- Optional als Zusatzfeld in `extra` mitnehmen, primär aber Abkürzung verwenden.

## 6. 10 Validierungs-Spiele für Basketball-Reference

Manuell gegen [basketball-reference.com] prüfbar. Mischung aus historischen und aktuellen Spielen, deterministisch (seed=42).
```
   game_id       date team_abbreviation_home team_abbreviation_away  pts_home  pts_away
0024800127 1948-12-22                    WAS                    PRO     102.0      77.0
0025000248 1951-02-04                    MNL                    BOS      98.0      84.0
0026200195 1963-01-12                    LAL                    SFW     119.0     114.0
0027700216 1977-11-30                    BOS                    CHI      98.0      92.0
0020100653 2002-02-01                    MEM                    LAL      85.0     100.0
0021300875 2014-03-01                    PHI                    WAS     103.0     122.0
0021501109 2016-03-29                    PHI                    CHA      85.0     100.0
0022100818 2022-02-08                    MEM                    LAC     135.0     109.0
0022101011 2022-03-12                    POR                    WAS     127.0     118.0
0022200520 2022-12-28                    NOP                    MIN     119.0     118.0
```

---
Report-Ende.
