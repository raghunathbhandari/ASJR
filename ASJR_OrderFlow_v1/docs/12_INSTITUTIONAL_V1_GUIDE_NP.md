# ASJR Institutional V1 — नेपाली Order Flow Trading Guide

© 2026 ASJR Trading UK | Manual PAPER trading | UK display time | USD

## 1. UI र Theme
- Default workspace: Charting & Trading (Visual Full); ASJR Menu बाट Institutional V1 खोल्नुहोस्।
- Institutional V1 को बायाँ ASJR Menu → Settings को तल Theme: Dark / Light छ। सुरुमा Dark हुन्छ। रोजेको theme browser localStorage मा सुरक्षित हुन्छ। यसले chart, footprint, profile, delta strip, context, DOM र tape को रङ परिवर्तन गर्छ। Trading controls र backend उस्तै रहन्छन्।

## 2. प्रत्येक भागको अर्थ
| भाग | अर्थ र प्रयोग |
|---|---|
| VWAP | Volume-weighted average price। माथि वा तलको मूल्यले market context देखाउँछ; आफैँमा entry signal होइन। हाम्रो VWAP captured footprint बाट अनुमान गरिएको हो। |
| Footprint | प्रत्येक candle को price row मा Sell quantity, पातलो OHLC candle, Buy quantity र Delta देखिन्छ। MES/MNQ मा quantity contracts हो, stocks मा shares हो। |
| Delta | Buy quantity − Sell quantity। उदाहरण: 977 − 282 = +695 contracts; classified volume = 1,259। हरेक transaction मा buyer र seller हुन्छ; bid/ask बाट कुन पक्ष आक्रामक थियो अनुमान गरिन्छ। |
| Unknown | वर्गीकरण गर्न नसकिएको quantity। Footprint को खैरो बिन्दु unknown हो। कुल volume मा यसलाई समावेश गरिन्छ तर delta मा होइन। |
| Bar POC | Footprint को सबैभन्दा बढी volume भएको row को outline। यो session POC सँग एउटै नहुन सक्छ। |
| Volume Profile | मूल्य अनुसार captured traded volume। लामो bar = धेरै कारोबार। HVN = उच्च volume क्षेत्र, LVN = कम volume क्षेत्र; दुवै सम्भावित प्रतिक्रिया क्षेत्र हुन्। |
| POC / VAH / VAL | POC = सर्वाधिक volume भएको price; VAH/VAL = value area का माथिल्लो/तल्लो सीमा। ~ चिन्ह भएका swing levels OHLCV आधारित अनुमान हुन्। |
| PDH / PDL | अघिल्लो session को high/low। |
| OVH / OVL | Opening value high/low, उपलब्ध instrument अनुसार। |
| RTH H / L | Regular trading hours high/low। |
| Bottom delta | प्रत्येक candle का captured footprint rows को कुल buy minus sell। — = footprint उपलब्ध छैन, zero होइन। |
| DOM L1 | वास्तविक best bid/ask price र resting quantity मात्र। अन्य price rows खाली छन्: depth अज्ञात, शून्य होइन। पूर्ण Level 2 उपलब्ध छैन। |
| Time & Sales | पछिल्ला 40 captured trades: UK समय, मूल्य, quantity र अनुमानित initiator side। यो पूर्ण historical tape होइन। |

## 3. Footprint कसरी पढ्ने
- हरियो delta = buying aggression; रातो delta = selling aggression। मूल्य बढ्छ/घट्छ भन्ने निश्चित होइन।
- धेरै selling भए पनि मूल्य तल जान नसके passive buying absorption सम्भव हुन्छ। धेरै buying भए पनि माथि जान नसके passive selling absorption सम्भव हुन्छ।
- मूल्य र aggression एउटै दिशामा बढ्दा continuation सम्भव हुन्छ।
- Zoom अनुसार price rows समूहबद्ध हुन सक्छन्; footer मा row size हेर्नुहोस्। MES/MNQ आधार tick = 0.25 point। Gold dot = historical/mixed OHLCV; candle मात्रै देखिए tick footprint अपूर्ण हुन सक्छ।

## 4. BUY अभ्यास (paper)
1. VWAP र market structure हेर्नुहोस्।
2. PDL, VAL, LVN वा अन्य सान्दर्भिक स्तरमा मूल्यको प्रतिक्रिया हेर्नुहोस्।
3. Selling aggression भए पनि मूल्य तल नजाने, absorption/rejection को सम्भावना जाँच्नुहोस्।
4. Footprint, delta, tape र उपलब्ध L1 quotes बाट मूल्यको प्रतिक्रिया पुष्टि गर्ने प्रयास गर्नुहोस्।
5. BUY → LIMIT/MARKET → Qty → Entry/SL/TP जाँच → OK। पुष्टि नहुँदासम्म प्रतीक्षा गर्नुहोस्।

## 5. SELL अभ्यास (paper)
1. VWAP र market structure हेर्नुहोस्।
2. PDH, VAH, LVN वा अन्य सान्दर्भिक स्तरमा प्रतिक्रिया हेर्नुहोस्।
3. Buying aggression भए पनि मूल्य माथि नजाने, absorption/rejection को सम्भावना जाँच्नुहोस्।
4. Footprint, delta, tape र उपलब्ध L1 quotes बाट मूल्यको प्रतिक्रिया पुष्टि गर्ने प्रयास गर्नुहोस्।
5. SELL → LIMIT/MARKET → Qty → Entry/SL/TP जाँच → OK।

यी शैक्षिक अभ्यास हुन्, स्वचालित signals वा प्रमाणित G7FX entry rules होइनन्।

## 6. जोखिम र order management
- MES को योजना: 1 contract मात्र, 10-point SL = $50 gross risk; 10–15-point TP = $50–$75 gross reward। Fees/slippage अतिरिक्त। MES 1 point = $5, tick 0.25 = $1.25।
- उदाहरण BUY 7300, SL 7290, TP 7310–7315; SELL 7300, SL 7310, TP 7290–7285।
- Entry/SL/TP drag वा fields बाट draft मिलाउन सकिन्छ। OK अघि order details जाँच्नुहोस्। TEST mode मा local validation मात्र हुन्छ। Existing open order management र confirmation rules परिवर्तन गरिएको छैन।
- 1-contract discipline operator rule हो; हालको साझा backend quantity hard lock छुट्टै pending requirement हो।
- Prior unresolved request भए IBKR मा reconcile गर्नुहोस्; blind resend वा journal clear नगर्नुहोस्। Live market data stale/unknown वा coverage अपूर्ण भए सावधानी अपनाउनुहोस्।

**Reading sequence:** Location → Aggression → Price reaction → Confirmation → Execution.

## 7. परीक्षण
Theme Dark/Light बदल्दा chart palette र labels पढ्न मिल्ने, DOM/Tape र VWAP स्पष्ट, refresh पछि preference retained, ticker/timeframe switch मा theme retained, र draft/order controls अपरिवर्तित भएको जाँच गर्नुहोस्। यो front-end update हो; Gateway/BOT restart आवश्यक छैन। Browser acceptance testing pending.

## 8. Candle OHLC / Change %
Chart माथिको दायाँ भागमा O (Open), H (High), L (Low), C (Close) र Chg % देखिन्छ। Default मा पछिल्लो उपलब्ध candle देखिन्छ। Crosshair अर्को candle मा लैजाँदा त्यस candle को समय र विवरण देखिन्छ; mouse हटाउँदा फेरि पछिल्लो candle देखिन्छ। Chg % = (Close − Open) / Open × 100; अघिल्लो candle वा session close सँगको परिवर्तन होइन। रोजेको scheme को पहिलो रङ सकारात्मक, दोस्रो नकारात्मक; उपलब्ध नभए —। बजार बन्द हुँदा पछिल्लो captured candle देखिन्छ, live होइन।

## 9. Candle colour palette
ASJR Menu → Theme को तल Colour scheme बाट रोज्नुहोस्। पहिलो रङ bullish candle, Buy र सकारात्मक Delta/P&L हो; दोस्रो bearish candle, Sell र नकारात्मक Delta/P&L हो। Green/Red (default), White/Blue, Green/Purple, Grey/White, MONK Yellow/Red, Teal/Red र Orange/Blue उपलब्ध छन्। यो Dark/Light बाट स्वतन्त्र browser preference हो। Candle, footprint quantity तथा cell, Delta text/bar/strip, Volume Profile को directional accent, DOM bid/ask, Time & Sales, OHLC change, BUY/SELL selection र TP/SL/P&L मा समान directional रङ लागू हुन्छ। PDH/PDL र RTH का पहिलेका red/green accent पनि scheme अनुसार बदलिन्छन्। VWAP, neutral volume, POC, value/other level categories, pending status, error/health warnings र ENTRY label अलग रहन्छन्। Light theme मा contrast कायम गर्न shade/outline फरक हुन सक्छ। सबै गणना र order logic उस्तै रहन्छन्।

## 10. Chart type र Delta divergence
Toolbar मा Charts भन्दा अगाडि icon सहित Normal, Footprint, Balloon, Line र Renko रोज्न सकिन्छ। Footprint default हो। Balloon ले captured ठूला trades देखाउँछ। Renko पूरा भएको source candle close बाट बनाइएको synthetic chart हो; brick size बदल्न सकिन्छ। प्रति-brick Delta अनुमान गरेर देखाइँदैन। Bullish candle मा negative Delta पनि हुन सक्छ, किनभने candle direction र aggressive buy/sell volume अलग हुन्। Absorption हुन सक्ने सम्भावना मात्र हो; location र price reaction जाँच्नुहोस्। Local draft valid भए पनि पुरानो unresolved request भए नयाँ order रोक्न सक्छ; IBKR बाट पुष्टि नगरी पुनः order नपठाउनुहोस्।

## 11. OHLC Points
OHLC क्षेत्रमा Pts = Close − Open र Chg % = (Close − Open) / Open × 100 देखिन्छ। दुवै selected/latest candle अनुसार बदलिन्छन्। Risk/Reward क्षेत्रमा पनि USD सँग signed price points देखिन्छ।
