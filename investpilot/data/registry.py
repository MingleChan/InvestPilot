"""Identity verification references (not market observations). No six-digit prefix inference."""
# AKShare SDK takes only a bare code. Refuse to lend it a market identity we cannot verify.
REFERENCES={
'SSE:600000:stock':('浦发银行','https://www.sse.com.cn/assortment/stock/list/info/company/index.shtml?COMPANY_CODE=600000'),
'SZSE:000001:stock':('平安银行','https://disc.static.szse.cn/disc/disk03/finalpage/2026-03-21/dfd80de4-dbef-407a-981a-6b62cfef0d8b.PDF'),
'SSE:510300:etf':('沪深300ETF华泰柏瑞','https://www.sse.com.cn/assortment/fund/list/etfinfo/basic/index.shtml?FUNDID=510300'),
'SSE:510330:etf':('沪深300ETF华夏','https://www.sse.com.cn/assortment/fund/list/etfinfo/basic/index.shtml?FUNDID=510330'),
'CNFUND:000001:fund':('华夏成长混合A','https://fund.chinaamc.com/upload/resources/file/2026/04/22/e102fd6f341f4e4badd99b1fc55facaf.pdf'),
}

