"""Bundled large-cap universe used to seed peer comparisons.

The universe is only a starting point: companies already cached in the local
database are considered first, and peers are still validated by loading their
statements through the normal report builder.

``group`` is a coarse comparison bucket. US groups are derived from SEC SIC
major groups (see ``group_from_sic``); HK/CN entries carry the industry label
reported by AKShare/CNINFO so the service can fall back to it when the live
lookup is rate-limited.
"""
from __future__ import annotations

from typing import Dict, List, Optional

US_UNIVERSE: List[Dict[str, str]] = [
    # technology / internet
    {"ticker": "AAPL", "name": "Apple Inc.", "group": "technology"},
    {"ticker": "MSFT", "name": "Microsoft Corporation", "group": "technology"},
    {"ticker": "GOOGL", "name": "Alphabet Inc.", "group": "technology"},
    {"ticker": "AMZN", "name": "Amazon.com, Inc.", "group": "technology"},
    {"ticker": "META", "name": "Meta Platforms, Inc.", "group": "technology"},
    {"ticker": "NVDA", "name": "NVIDIA Corporation", "group": "technology"},
    {"ticker": "AVGO", "name": "Broadcom Inc.", "group": "technology"},
    {"ticker": "ORCL", "name": "Oracle Corporation", "group": "technology"},
    {"ticker": "CRM", "name": "Salesforce, Inc.", "group": "technology"},
    {"ticker": "ADBE", "name": "Adobe Inc.", "group": "technology"},
    {"ticker": "AMD", "name": "Advanced Micro Devices, Inc.", "group": "technology"},
    {"ticker": "INTC", "name": "Intel Corporation", "group": "technology"},
    {"ticker": "CSCO", "name": "Cisco Systems, Inc.", "group": "technology"},
    {"ticker": "QCOM", "name": "Qualcomm Incorporated", "group": "technology"},
    {"ticker": "TXN", "name": "Texas Instruments Incorporated", "group": "technology"},
    {"ticker": "IBM", "name": "International Business Machines Corporation", "group": "technology"},
    {"ticker": "NOW", "name": "ServiceNow, Inc.", "group": "technology"},
    {"ticker": "INTU", "name": "Intuit Inc.", "group": "technology"},
    {"ticker": "AMAT", "name": "Applied Materials, Inc.", "group": "technology"},
    {"ticker": "MU", "name": "Micron Technology, Inc.", "group": "technology"},
    {"ticker": "LRCX", "name": "Lam Research Corporation", "group": "technology"},
    {"ticker": "ADI", "name": "Analog Devices, Inc.", "group": "technology"},
    {"ticker": "KLAC", "name": "KLA Corporation", "group": "technology"},
    {"ticker": "ANET", "name": "Arista Networks, Inc.", "group": "technology"},
    {"ticker": "PANW", "name": "Palo Alto Networks, Inc.", "group": "technology"},
    {"ticker": "SNPS", "name": "Synopsys, Inc.", "group": "technology"},
    {"ticker": "CDNS", "name": "Cadence Design Systems, Inc.", "group": "technology"},
    {"ticker": "MSI", "name": "Motorola Solutions, Inc.", "group": "technology"},
    {"ticker": "HPQ", "name": "HP Inc.", "group": "technology"},
    {"ticker": "DELL", "name": "Dell Technologies Inc.", "group": "technology"},
    {"ticker": "ACN", "name": "Accenture plc", "group": "technology"},
    {"ticker": "EPAM", "name": "EPAM Systems, Inc.", "group": "technology"},
    {"ticker": "FTNT", "name": "Fortinet, Inc.", "group": "technology"},
    {"ticker": "NXPI", "name": "NXP Semiconductors N.V.", "group": "technology"},
    {"ticker": "MCHP", "name": "Microchip Technology Incorporated", "group": "technology"},
    {"ticker": "ON", "name": "ON Semiconductor Corporation", "group": "technology"},
    # banks
    {"ticker": "JPM", "name": "JPMorgan Chase & Co.", "group": "banks"},
    {"ticker": "BAC", "name": "Bank of America Corporation", "group": "banks"},
    {"ticker": "C", "name": "Citigroup Inc.", "group": "banks"},
    {"ticker": "WFC", "name": "Wells Fargo & Company", "group": "banks"},
    {"ticker": "GS", "name": "The Goldman Sachs Group, Inc.", "group": "banks"},
    {"ticker": "MS", "name": "Morgan Stanley", "group": "banks"},
    {"ticker": "SCHW", "name": "The Charles Schwab Corporation", "group": "banks"},
    {"ticker": "AXP", "name": "American Express Company", "group": "banks"},
    {"ticker": "USB", "name": "U.S. Bancorp", "group": "banks"},
    {"ticker": "PNC", "name": "The PNC Financial Services Group, Inc.", "group": "banks"},
    {"ticker": "TFC", "name": "Truist Financial Corporation", "group": "banks"},
    {"ticker": "COF", "name": "Capital One Financial Corporation", "group": "banks"},
    {"ticker": "BK", "name": "The Bank of New York Mellon Corporation", "group": "banks"},
    {"ticker": "STT", "name": "State Street Corporation", "group": "banks"},
    {"ticker": "FITB", "name": "Fifth Third Bancorp", "group": "banks"},
    {"ticker": "HBAN", "name": "Huntington Bancshares Incorporated", "group": "banks"},
    {"ticker": "RF", "name": "Regions Financial Corporation", "group": "banks"},
    {"ticker": "KEY", "name": "KeyCorp", "group": "banks"},
    {"ticker": "CFG", "name": "Citizens Financial Group, Inc.", "group": "banks"},
    {"ticker": "MTB", "name": "M&T Bank Corporation", "group": "banks"},
    # insurance
    {"ticker": "BRK.B", "name": "Berkshire Hathaway Inc.", "group": "insurance"},
    {"ticker": "PGR", "name": "The Progressive Corporation", "group": "insurance"},
    {"ticker": "ALL", "name": "The Allstate Corporation", "group": "insurance"},
    {"ticker": "TRV", "name": "The Travelers Companies, Inc.", "group": "insurance"},
    {"ticker": "CB", "name": "Chubb Limited", "group": "insurance"},
    {"ticker": "AIG", "name": "American International Group, Inc.", "group": "insurance"},
    {"ticker": "MET", "name": "MetLife, Inc.", "group": "insurance"},
    {"ticker": "PRU", "name": "Prudential Financial, Inc.", "group": "insurance"},
    {"ticker": "AFL", "name": "Aflac Incorporated", "group": "insurance"},
    {"ticker": "AON", "name": "Aon plc", "group": "insurance"},
    {"ticker": "MMC", "name": "Marsh & McLennan Companies, Inc.", "group": "insurance"},
    # healthcare / pharma
    {"ticker": "JNJ", "name": "Johnson & Johnson", "group": "healthcare"},
    {"ticker": "UNH", "name": "UnitedHealth Group Incorporated", "group": "healthcare"},
    {"ticker": "LLY", "name": "Eli Lilly and Company", "group": "healthcare"},
    {"ticker": "MRK", "name": "Merck & Co., Inc.", "group": "healthcare"},
    {"ticker": "ABBV", "name": "AbbVie Inc.", "group": "healthcare"},
    {"ticker": "PFE", "name": "Pfizer Inc.", "group": "healthcare"},
    {"ticker": "TMO", "name": "Thermo Fisher Scientific Inc.", "group": "healthcare"},
    {"ticker": "ABT", "name": "Abbott Laboratories", "group": "healthcare"},
    {"ticker": "AMGN", "name": "Amgen Inc.", "group": "healthcare"},
    {"ticker": "GILD", "name": "Gilead Sciences, Inc.", "group": "healthcare"},
    {"ticker": "BMY", "name": "Bristol-Myers Squibb Company", "group": "healthcare"},
    {"ticker": "MDT", "name": "Medtronic plc", "group": "healthcare"},
    {"ticker": "ISRG", "name": "Intuitive Surgical, Inc.", "group": "healthcare"},
    {"ticker": "SYK", "name": "Stryker Corporation", "group": "healthcare"},
    {"ticker": "DHR", "name": "Danaher Corporation", "group": "healthcare"},
    {"ticker": "VRTX", "name": "Vertex Pharmaceuticals Incorporated", "group": "healthcare"},
    {"ticker": "REGN", "name": "Regeneron Pharmaceuticals, Inc.", "group": "healthcare"},
    {"ticker": "CI", "name": "The Cigna Group", "group": "healthcare"},
    {"ticker": "CVS", "name": "CVS Health Corporation", "group": "healthcare"},
    {"ticker": "ELV", "name": "Elevance Health, Inc.", "group": "healthcare"},
    {"ticker": "ZTS", "name": "Zoetis Inc.", "group": "healthcare"},
    # consumer
    {"ticker": "PG", "name": "The Procter & Gamble Company", "group": "consumer"},
    {"ticker": "PEP", "name": "PepsiCo, Inc.", "group": "consumer"},
    {"ticker": "KO", "name": "The Coca-Cola Company", "group": "consumer"},
    {"ticker": "COST", "name": "Costco Wholesale Corporation", "group": "consumer"},
    {"ticker": "WMT", "name": "Walmart Inc.", "group": "consumer"},
    {"ticker": "HD", "name": "The Home Depot, Inc.", "group": "consumer"},
    {"ticker": "LOW", "name": "Lowe's Companies, Inc.", "group": "consumer"},
    {"ticker": "MCD", "name": "McDonald's Corporation", "group": "consumer"},
    {"ticker": "SBUX", "name": "Starbucks Corporation", "group": "consumer"},
    {"ticker": "NKE", "name": "NIKE, Inc.", "group": "consumer"},
    {"ticker": "TGT", "name": "Target Corporation", "group": "consumer"},
    {"ticker": "DG", "name": "Dollar General Corporation", "group": "consumer"},
    {"ticker": "DLTR", "name": "Dollar Tree, Inc.", "group": "consumer"},
    {"ticker": "CL", "name": "Colgate-Palmolive Company", "group": "consumer"},
    {"ticker": "KMB", "name": "Kimberly-Clark Corporation", "group": "consumer"},
    {"ticker": "GIS", "name": "General Mills, Inc.", "group": "consumer"},
    {"ticker": "K", "name": "Kellanova", "group": "consumer"},
    {"ticker": "HSY", "name": "The Hershey Company", "group": "consumer"},
    {"ticker": "MDLZ", "name": "Mondelez International, Inc.", "group": "consumer"},
    {"ticker": "MO", "name": "Altria Group, Inc.", "group": "consumer"},
    {"ticker": "PM", "name": "Philip Morris International Inc.", "group": "consumer"},
    {"ticker": "EL", "name": "The Estée Lauder Companies Inc.", "group": "consumer"},
    {"ticker": "LULU", "name": "Lululemon Athletica Inc.", "group": "consumer"},
    # energy
    {"ticker": "XOM", "name": "Exxon Mobil Corporation", "group": "energy"},
    {"ticker": "CVX", "name": "Chevron Corporation", "group": "energy"},
    {"ticker": "COP", "name": "ConocoPhillips", "group": "energy"},
    {"ticker": "EOG", "name": "EOG Resources, Inc.", "group": "energy"},
    {"ticker": "SLB", "name": "Schlumberger Limited", "group": "energy"},
    {"ticker": "OXY", "name": "Occidental Petroleum Corporation", "group": "energy"},
    {"ticker": "PSX", "name": "Phillips 66", "group": "energy"},
    {"ticker": "MPC", "name": "Marathon Petroleum Corporation", "group": "energy"},
    {"ticker": "VLO", "name": "Valero Energy Corporation", "group": "energy"},
    {"ticker": "WMB", "name": "The Williams Companies, Inc.", "group": "energy"},
    {"ticker": "KMI", "name": "Kinder Morgan, Inc.", "group": "energy"},
    {"ticker": "OKE", "name": "ONEOK, Inc.", "group": "energy"},
    # industrials
    {"ticker": "CAT", "name": "Caterpillar Inc.", "group": "industrials"},
    {"ticker": "BA", "name": "The Boeing Company", "group": "industrials"},
    {"ticker": "GE", "name": "GE Aerospace", "group": "industrials"},
    {"ticker": "HON", "name": "Honeywell International Inc.", "group": "industrials"},
    {"ticker": "MMM", "name": "3M Company", "group": "industrials"},
    {"ticker": "LMT", "name": "Lockheed Martin Corporation", "group": "industrials"},
    {"ticker": "RTX", "name": "RTX Corporation", "group": "industrials"},
    {"ticker": "GD", "name": "General Dynamics Corporation", "group": "industrials"},
    {"ticker": "NOC", "name": "Northrop Grumman Corporation", "group": "industrials"},
    {"ticker": "EMR", "name": "Emerson Electric Co.", "group": "industrials"},
    {"ticker": "ETN", "name": "Eaton Corporation plc", "group": "industrials"},
    {"ticker": "ITW", "name": "Illinois Tool Works Inc.", "group": "industrials"},
    {"ticker": "PH", "name": "Parker-Hannifin Corporation", "group": "industrials"},
    {"ticker": "CSX", "name": "CSX Corporation", "group": "industrials"},
    {"ticker": "UNP", "name": "Union Pacific Corporation", "group": "industrials"},
    {"ticker": "UPS", "name": "United Parcel Service, Inc.", "group": "industrials"},
    {"ticker": "FDX", "name": "FedEx Corporation", "group": "industrials"},
    {"ticker": "DE", "name": "Deere & Company", "group": "industrials"},
    # utilities / telecom / real estate / materials
    {"ticker": "NEE", "name": "NextEra Energy, Inc.", "group": "utilities"},
    {"ticker": "DUK", "name": "Duke Energy Corporation", "group": "utilities"},
    {"ticker": "SO", "name": "The Southern Company", "group": "utilities"},
    {"ticker": "D", "name": "Dominion Energy, Inc.", "group": "utilities"},
    {"ticker": "AEP", "name": "American Electric Power Company, Inc.", "group": "utilities"},
    {"ticker": "EXC", "name": "Exelon Corporation", "group": "utilities"},
    {"ticker": "XEL", "name": "Xcel Energy Inc.", "group": "utilities"},
    {"ticker": "SRE", "name": "Sempra", "group": "utilities"},
    {"ticker": "PEG", "name": "Public Service Enterprise Group Incorporated", "group": "utilities"},
    {"ticker": "ED", "name": "Consolidated Edison, Inc.", "group": "utilities"},
    {"ticker": "T", "name": "AT&T Inc.", "group": "telecom"},
    {"ticker": "VZ", "name": "Verizon Communications Inc.", "group": "telecom"},
    {"ticker": "TMUS", "name": "T-Mobile US, Inc.", "group": "telecom"},
    {"ticker": "CMCSA", "name": "Comcast Corporation", "group": "telecom"},
    {"ticker": "CHTR", "name": "Charter Communications, Inc.", "group": "telecom"},
    {"ticker": "DIS", "name": "The Walt Disney Company", "group": "telecom"},
    {"ticker": "NFLX", "name": "Netflix, Inc.", "group": "telecom"},
    {"ticker": "AMT", "name": "American Tower Corporation", "group": "real_estate"},
    {"ticker": "PLD", "name": "Prologis, Inc.", "group": "real_estate"},
    {"ticker": "CCI", "name": "Crown Castle Inc.", "group": "real_estate"},
    {"ticker": "EQIX", "name": "Equinix, Inc.", "group": "real_estate"},
    {"ticker": "SPG", "name": "Simon Property Group, Inc.", "group": "real_estate"},
    {"ticker": "O", "name": "Realty Income Corporation", "group": "real_estate"},
    {"ticker": "PSA", "name": "Public Storage", "group": "real_estate"},
    {"ticker": "WELL", "name": "Welltower Inc.", "group": "real_estate"},
    {"ticker": "DLR", "name": "Digital Realty Trust, Inc.", "group": "real_estate"},
    {"ticker": "AVB", "name": "AvalonBay Communities, Inc.", "group": "real_estate"},
    {"ticker": "LIN", "name": "Linde plc", "group": "materials"},
    {"ticker": "APD", "name": "Air Products and Chemicals, Inc.", "group": "materials"},
    {"ticker": "SHW", "name": "The Sherwin-Williams Company", "group": "materials"},
    {"ticker": "FCX", "name": "Freeport-McMoRan Inc.", "group": "materials"},
    {"ticker": "NEM", "name": "Newmont Corporation", "group": "materials"},
    {"ticker": "DOW", "name": "Dow Inc.", "group": "materials"},
    {"ticker": "DD", "name": "DuPont de Nemours, Inc.", "group": "materials"},
    {"ticker": "ECL", "name": "Ecolab Inc.", "group": "materials"},
]


ASIA_UNIVERSE: List[Dict[str, str]] = [
    # Hong Kong
    {"ticker": "0700.HK", "name": "Tencent Holdings Limited", "market": "HK", "group": "technology", "industry": "软件服务"},
    {"ticker": "9988.HK", "name": "Alibaba Group Holding Limited", "market": "HK", "group": "technology", "industry": "软件服务"},
    {"ticker": "3690.HK", "name": "Meituan", "market": "HK", "group": "technology", "industry": "软件服务"},
    {"ticker": "9618.HK", "name": "JD.com, Inc.", "market": "HK", "group": "technology", "industry": "软件服务"},
    {"ticker": "1810.HK", "name": "Xiaomi Corporation", "market": "HK", "group": "technology", "industry": "资讯科技器材"},
    {"ticker": "9888.HK", "name": "Baidu, Inc.", "market": "HK", "group": "technology", "industry": "软件服务"},
    {"ticker": "9999.HK", "name": "NetEase, Inc.", "market": "HK", "group": "technology", "industry": "软件服务"},
    {"ticker": "1024.HK", "name": "Kuaishou Technology", "market": "HK", "group": "technology", "industry": "软件服务"},
    {"ticker": "0941.HK", "name": "China Mobile Limited", "market": "HK", "group": "telecom", "industry": "电讯"},
    {"ticker": "0762.HK", "name": "China Unicom (Hong Kong) Limited", "market": "HK", "group": "telecom", "industry": "电讯"},
    {"ticker": "0728.HK", "name": "China Telecom Corporation Limited", "market": "HK", "group": "telecom", "industry": "电讯"},
    {"ticker": "0005.HK", "name": "HSBC Holdings plc", "market": "HK", "group": "banks", "industry": "银行"},
    {"ticker": "0939.HK", "name": "China Construction Bank Corporation", "market": "HK", "group": "banks", "industry": "银行"},
    {"ticker": "1398.HK", "name": "Industrial and Commercial Bank of China Limited", "market": "HK", "group": "banks", "industry": "银行"},
    {"ticker": "3988.HK", "name": "Bank of China Limited", "market": "HK", "group": "banks", "industry": "银行"},
    {"ticker": "2388.HK", "name": "BOC Hong Kong (Holdings) Limited", "market": "HK", "group": "banks", "industry": "银行"},
    {"ticker": "0011.HK", "name": "Hang Seng Bank Limited", "market": "HK", "group": "banks", "industry": "银行"},
    {"ticker": "1299.HK", "name": "AIA Group Limited", "market": "HK", "group": "insurance", "industry": "保险"},
    {"ticker": "2318.HK", "name": "Ping An Insurance (Group) Company of China", "market": "HK", "group": "insurance", "industry": "保险"},
    {"ticker": "2628.HK", "name": "China Life Insurance Company Limited", "market": "HK", "group": "insurance", "industry": "保险"},
    {"ticker": "0883.HK", "name": "CNOOC Limited", "market": "HK", "group": "energy", "industry": "石油及天然气"},
    {"ticker": "1088.HK", "name": "China Shenhua Energy Company Limited", "market": "HK", "group": "energy", "industry": "煤炭"},
    {"ticker": "0386.HK", "name": "China Petroleum & Chemical Corporation", "market": "HK", "group": "energy", "industry": "石油及天然气"},
    {"ticker": "0857.HK", "name": "PetroChina Company Limited", "market": "HK", "group": "energy", "industry": "石油及天然气"},
    {"ticker": "2020.HK", "name": "ANTA Sports Products Limited", "market": "HK", "group": "consumer", "industry": "纺织及服饰"},
    {"ticker": "2331.HK", "name": "Li Ning Company Limited", "market": "HK", "group": "consumer", "industry": "纺织及服饰"},
    {"ticker": "1929.HK", "name": "Chow Tai Fook Jewellery Group Limited", "market": "HK", "group": "consumer", "industry": "专业零售"},
    {"ticker": "9633.HK", "name": "Nongfu Spring Co., Ltd.", "market": "HK", "group": "consumer", "industry": "食物饮品"},
    {"ticker": "0291.HK", "name": "China Resources Beer (Holdings) Company Limited", "market": "HK", "group": "consumer", "industry": "食物饮品"},
    {"ticker": "1044.HK", "name": "Hengan International Group Company Limited", "market": "HK", "group": "consumer", "industry": "家庭及个人护理用品"},
    {"ticker": "2319.HK", "name": "China Mengniu Dairy Company Limited", "market": "HK", "group": "consumer", "industry": "食物饮品"},
    {"ticker": "1876.HK", "name": "Budweiser Brewing Company APAC Limited", "market": "HK", "group": "consumer", "industry": "食物饮品"},
    {"ticker": "0016.HK", "name": "Sun Hung Kai Properties Limited", "market": "HK", "group": "real_estate", "industry": "地产"},
    {"ticker": "1113.HK", "name": "CK Asset Holdings Limited", "market": "HK", "group": "real_estate", "industry": "地产"},
    {"ticker": "0001.HK", "name": "CK Hutchison Holdings Limited", "market": "HK", "group": "industrials", "industry": "综合企业"},
    {"ticker": "0669.HK", "name": "Techtronic Industries Company Limited", "market": "HK", "group": "industrials", "industry": "电器及电子产品"},
    {"ticker": "2382.HK", "name": "Sunny Optical Technology (Group) Company Limited", "market": "HK", "group": "technology", "industry": "资讯科技器材"},
    {"ticker": "1093.HK", "name": "CSPC Pharmaceutical Group Limited", "market": "HK", "group": "healthcare", "industry": "药品及生物科技"},
    {"ticker": "1177.HK", "name": "Sino Biopharmaceutical Limited", "market": "HK", "group": "healthcare", "industry": "药品及生物科技"},
    # China A-shares
    {"ticker": "600519.SS", "name": "Kweichow Moutai Co., Ltd.", "market": "CN", "group": "consumer", "industry": "酒、饮料和精制茶制造业"},
    {"ticker": "000858.SZ", "name": "Wuliangye Yibin Co., Ltd.", "market": "CN", "group": "consumer", "industry": "酒、饮料和精制茶制造业"},
    {"ticker": "000568.SZ", "name": "Luzhou Laojiao Co., Ltd.", "market": "CN", "group": "consumer", "industry": "酒、饮料和精制茶制造业"},
    {"ticker": "600809.SS", "name": "Shanxi Xinghuacun Fen Wine Factory Co., Ltd.", "market": "CN", "group": "consumer", "industry": "酒、饮料和精制茶制造业"},
    {"ticker": "002304.SZ", "name": "Jiangsu Yanghe Brewery Joint-Stock Co., Ltd.", "market": "CN", "group": "consumer", "industry": "酒、饮料和精制茶制造业"},
    {"ticker": "600779.SS", "name": "Sichuan Swellfun Co., Ltd.", "market": "CN", "group": "consumer", "industry": "酒、饮料和精制茶制造业"},
    {"ticker": "603369.SS", "name": "Jiangsu King's Luck Brewery Joint-Stock Co., Ltd.", "market": "CN", "group": "consumer", "industry": "酒、饮料和精制茶制造业"},
    {"ticker": "600887.SS", "name": "Inner Mongolia Yili Industrial Group Co., Ltd.", "market": "CN", "group": "consumer", "industry": "食品制造业"},
    {"ticker": "603288.SS", "name": "Foshan Haitian Flavouring and Food Company Ltd.", "market": "CN", "group": "consumer", "industry": "食品制造业"},
    {"ticker": "000333.SZ", "name": "Midea Group Co., Ltd.", "market": "CN", "group": "consumer", "industry": "电气机械和器材制造业"},
    {"ticker": "600690.SS", "name": "Haier Smart Home Co., Ltd.", "market": "CN", "group": "consumer", "industry": "电气机械和器材制造业"},
    {"ticker": "600036.SS", "name": "China Merchants Bank Co., Ltd.", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "601398.SS", "name": "Industrial and Commercial Bank of China Limited", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "601288.SS", "name": "Agricultural Bank of China Limited", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "601939.SS", "name": "China Construction Bank Corporation", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "601988.SS", "name": "Bank of China Limited", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "600016.SS", "name": "China Minsheng Banking Corp., Ltd.", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "601166.SS", "name": "Industrial Bank Co., Ltd.", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "600000.SS", "name": "Shanghai Pudong Development Bank Co., Ltd.", "market": "CN", "group": "banks", "industry": "货币金融服务"},
    {"ticker": "601318.SS", "name": "Ping An Insurance (Group) Company of China", "market": "CN", "group": "insurance", "industry": "保险业"},
    {"ticker": "601601.SS", "name": "China Pacific Insurance (Group) Co., Ltd.", "market": "CN", "group": "insurance", "industry": "保险业"},
    {"ticker": "601628.SS", "name": "China Life Insurance Company Limited", "market": "CN", "group": "insurance", "industry": "保险业"},
    {"ticker": "601336.SS", "name": "New China Life Insurance Company Ltd.", "market": "CN", "group": "insurance", "industry": "保险业"},
    {"ticker": "002415.SZ", "name": "Hangzhou Hikvision Digital Technology Co., Ltd.", "market": "CN", "group": "technology", "industry": "计算机、通信和其他电子设备制造业"},
    {"ticker": "000725.SZ", "name": "BOE Technology Group Co., Ltd.", "market": "CN", "group": "technology", "industry": "计算机、通信和其他电子设备制造业"},
    {"ticker": "002475.SZ", "name": "Luxshare Precision Industry Co., Ltd.", "market": "CN", "group": "technology", "industry": "计算机、通信和其他电子设备制造业"},
    {"ticker": "300750.SZ", "name": "Contemporary Amperex Technology Co., Limited", "market": "CN", "group": "technology", "industry": "电气机械和器材制造业"},
    {"ticker": "601138.SS", "name": "Foxconn Industrial Internet Co., Ltd.", "market": "CN", "group": "technology", "industry": "计算机、通信和其他电子设备制造业"},
    {"ticker": "000063.SZ", "name": "ZTE Corporation", "market": "CN", "group": "technology", "industry": "计算机、通信和其他电子设备制造业"},
    {"ticker": "002230.SZ", "name": "iFLYTEK Co., Ltd.", "market": "CN", "group": "technology", "industry": "软件和信息技术服务业"},
    {"ticker": "688981.SS", "name": "Semiconductor Manufacturing International Corporation", "market": "CN", "group": "technology", "industry": "计算机、通信和其他电子设备制造业"},
    {"ticker": "601857.SS", "name": "PetroChina Company Limited", "market": "CN", "group": "energy", "industry": "石油和天然气开采业"},
    {"ticker": "600028.SS", "name": "China Petroleum & Chemical Corporation", "market": "CN", "group": "energy", "industry": "石油和天然气开采业"},
    {"ticker": "601088.SS", "name": "China Shenhua Energy Company Limited", "market": "CN", "group": "energy", "industry": "煤炭开采和洗选业"},
    {"ticker": "600188.SS", "name": "Yankuang Energy Group Company Limited", "market": "CN", "group": "energy", "industry": "煤炭开采和洗选业"},
    {"ticker": "600276.SS", "name": "Jiangsu Hengrui Pharmaceuticals Co., Ltd.", "market": "CN", "group": "healthcare", "industry": "医药制造业"},
    {"ticker": "000538.SZ", "name": "Yunnan Baiyao Group Co., Ltd.", "market": "CN", "group": "healthcare", "industry": "医药制造业"},
    {"ticker": "300760.SZ", "name": "Shenzhen Mindray Bio-Medical Electronics Co., Ltd.", "market": "CN", "group": "healthcare", "industry": "专用设备制造业"},
    {"ticker": "600196.SS", "name": "Shanghai Fosun Pharmaceutical (Group) Co., Ltd.", "market": "CN", "group": "healthcare", "industry": "医药制造业"},
    {"ticker": "600031.SS", "name": "Sany Heavy Industry Co., Ltd.", "market": "CN", "group": "industrials", "industry": "专用设备制造业"},
    {"ticker": "000157.SZ", "name": "Zoomlion Heavy Industry Science and Technology Co., Ltd.", "market": "CN", "group": "industrials", "industry": "专用设备制造业"},
    {"ticker": "601766.SS", "name": "CRRC Corporation Limited", "market": "CN", "group": "industrials", "industry": "铁路、船舶、航空航天和其他运输设备制造业"},
    {"ticker": "600406.SS", "name": "NARI Technology Co., Ltd.", "market": "CN", "group": "industrials", "industry": "软件和信息技术服务业"},
]


SIC_GROUP_RANGES = [
    (3570, 3579, "technology"),
    (3660, 3699, "technology"),
    (7370, 7379, "technology"),
    (6000, 6199, "banks"),
    (6300, 6411, "insurance"),
    (2830, 2839, "healthcare"),
    (8000, 8099, "healthcare"),
    (1300, 1399, "energy"),
    (2900, 2999, "energy"),
    (4800, 4899, "telecom"),
    (4900, 4999, "utilities"),
    (6500, 6599, "real_estate"),
    (2800, 2899, "materials"),
    (3300, 3399, "materials"),
    (2000, 2199, "consumer"),
    (5200, 5999, "consumer"),
    (3400, 3569, "industrials"),
    (3580, 3659, "industrials"),
    (3700, 3799, "industrials"),
    (4000, 4799, "industrials"),
]


INDUSTRY_GROUP_KEYWORDS = [
    ("technology", ("软件", "互联网", "计算机", "通信", "电子", "半导体", "资讯科技", "信息技术")),
    ("banks", ("银行", "货币金融")),
    ("insurance", ("保险",)),
    ("energy", ("石油", "天然气", "煤炭", "能源")),
    ("healthcare", ("医药", "医疗", "生物", "药品")),
    ("consumer", ("酒", "饮料", "食品", "纺织", "服饰", "零售", "家庭", "家电", "个人护理")),
    ("real_estate", ("地产", "房地产")),
    ("telecom", ("电讯", "电信",)),
    ("utilities", ("公用", "电力")),
    ("materials", ("材料", "化工", "金属", "采矿")),
    ("industrials", ("资本货物", "工业", "机械", "设备", "运输")),
]


def group_from_sic(sic: Optional[str]) -> Optional[str]:
    if not sic:
        return None
    try:
        code = int(str(sic).strip())
    except (TypeError, ValueError):
        return None
    for low, high, group in SIC_GROUP_RANGES:
        if low <= code <= high:
            return group
    return None


def group_from_industry(industry: Optional[str]) -> Optional[str]:
    if not industry:
        return None
    text = str(industry)
    for group, keywords in INDUSTRY_GROUP_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return group
    return None


SECTOR_LABELS = {
    "technology": "Technology",
    "banks": "Financials",
    "insurance": "Financials",
    "healthcare": "Healthcare",
    "energy": "Energy",
    "telecom": "Communication Services",
    "utilities": "Utilities",
    "real_estate": "Real Estate",
    "materials": "Materials",
    "consumer": "Consumer",
    "industrials": "Industrials",
}

# Template buckets used by the metric/peer layer; never shown verbatim.
_BUCKET_TOKENS = {
    "bank": "Financials",
    "banking": "Financials",
    "insurance": "Financials",
    "financial": "Financials",
    "financials": "Financials",
    "industrial": "Industrials",
    "industrials": "Industrials",
    "regular": "Industrials",
}


def sector_label(sic=None, industry=None, sector_bucket=None) -> str:
    """Human-readable sector for report headers.

    Falls back to the provider industry string (Asian caches carry names such
    as "Communication Services") and finally to the bank/industrial split the
    metric templates use.
    """
    group = group_from_sic(sic) or group_from_industry(industry)
    label = SECTOR_LABELS.get(group or "")
    if label:
        return label
    bucket = str(sector_bucket or "").strip().lower()
    if bucket in SECTOR_LABELS:
        return SECTOR_LABELS[bucket]
    if bucket in ("bank", "banking", "insurance"):
        return "Financials"
    if bucket in ("industrial", "industrials"):
        return "Industrials"
    text = str(industry or "").strip()
    if text.lower() in _BUCKET_TOKENS:
        return _BUCKET_TOKENS[text.lower()]
    if text:
        return text[:40]
    return _BUCKET_TOKENS.get(str(sector_bucket or "").strip().lower(), "Industrials")


def universe_for(market: str) -> List[Dict[str, str]]:
    if market == "US":
        return US_UNIVERSE
    return [item for item in ASIA_UNIVERSE if item.get("market") == market]


def all_universe_by_ticker() -> Dict[str, Dict[str, str]]:
    entries: Dict[str, Dict[str, str]] = {}
    for item in US_UNIVERSE:
        entries[item["ticker"]] = {**item, "market": "US"}
    for item in ASIA_UNIVERSE:
        entries[item["ticker"]] = item
    return entries
