// AZZAM711 SERVER - local file receiver (SAFE DEFAULT: live execution disabled)
#property strict
#property version "1.00"
#include <Trade/Trade.mqh>
input long AllowedLogin = 28913560;
input string AllowedServer = "Weltrade-Real";
input string TradeSymbol = "XAUUSD";
input double FixedLot = 0.01;
input int PollSeconds = 2;
input int MaxSpreadPoints = 100;
input ulong MagicNumber = 7112026;
input bool EnableLiveTrading = false; // Keep false until manually verified.
CTrade trade;

void WriteResult(string id,string status,string detail)
{
   int h=FileOpen("Alhaidani\\result.txt",FILE_WRITE|FILE_TXT|FILE_COMMON|FILE_ANSI);
   if(h!=INVALID_HANDLE){ FileWriteString(h,id+"|"+status+"|"+detail); FileClose(h); }
}
bool HasOurPosition()
{
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong ticket=PositionGetTicket(i);
      if(ticket>0 && PositionGetString(POSITION_SYMBOL)==TradeSymbol &&
         (ulong)PositionGetInteger(POSITION_MAGIC)==MagicNumber) return true;
   }
   return false;
}
void ProcessCommand()
{
   if(!FileIsExist("Alhaidani\\command.txt",FILE_COMMON)) return;
   int h=FileOpen("Alhaidani\\command.txt",FILE_READ|FILE_TXT|FILE_COMMON|FILE_ANSI);
   if(h==INVALID_HANDLE) return;
   string line=FileReadString(h); FileClose(h);
   string a[]; int n=StringSplit(line,'|',a);
   if(n!=6) return;
   string id=a[0], symbol=a[1], side=a[2];
   double lot=StringToDouble(a[3]), sl=StringToDouble(a[4]), tp=StringToDouble(a[5]);
   FileDelete("Alhaidani\\command.txt",FILE_COMMON);
   if(!EnableLiveTrading){WriteResult(id,"FAIL","LIVE_DISABLED");return;}
   if(AccountInfoInteger(ACCOUNT_LOGIN)!=AllowedLogin ||
      AccountInfoString(ACCOUNT_SERVER)!=AllowedServer ||
      _Symbol!=TradeSymbol || symbol!=TradeSymbol)
   {WriteResult(id,"FAIL","ACCOUNT_OR_SYMBOL");return;}
   if(lot!=FixedLot || lot<=0 || sl<=0 || tp<=0 || (side!="BUY" && side!="SELL"))
   {WriteResult(id,"FAIL","INVALID_FIELDS");return;}
   MqlTick tick;
   if(!SymbolInfoTick(TradeSymbol,tick)){WriteResult(id,"FAIL","NO_TICK");return;}
   double point=SymbolInfoDouble(TradeSymbol,SYMBOL_POINT);
   if(point<=0 || (tick.ask-tick.bid)/point>MaxSpreadPoints)
   {WriteResult(id,"FAIL","SPREAD");return;}
   if(HasOurPosition()){WriteResult(id,"FAIL","POSITION_EXISTS");return;}
   int digits=(int)SymbolInfoInteger(TradeSymbol,SYMBOL_DIGITS);
   sl=NormalizeDouble(sl,digits); tp=NormalizeDouble(tp,digits);
   double price=(side=="BUY"?tick.ask:tick.bid);
   long stops=SymbolInfoInteger(TradeSymbol,SYMBOL_TRADE_STOPS_LEVEL);
   double minDist=stops*point;
   if(side=="BUY" && !(sl<price-minDist && tp>price+minDist))
   {WriteResult(id,"FAIL","INVALID_STOPS");return;}
   if(side=="SELL" && !(sl>price+minDist && tp<price-minDist))
   {WriteResult(id,"FAIL","INVALID_STOPS");return;}
   trade.SetExpertMagicNumber(MagicNumber);
   trade.SetDeviationInPoints(30);
   bool sent=(side=="BUY")?trade.Buy(lot,TradeSymbol,0,sl,tp,"AZZAM711 #"+id):
                           trade.Sell(lot,TradeSymbol,0,sl,tp,"AZZAM711 #"+id);
   if(!sent){WriteResult(id,"FAIL",IntegerToString((int)trade.ResultRetcode()));return;}
   // Confirm an actual position exists; a successful send alone is not enough.
   bool found=false; ulong ticket=0;
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong t=PositionGetTicket(i);
      if(t>0 && PositionGetString(POSITION_SYMBOL)==TradeSymbol &&
         (ulong)PositionGetInteger(POSITION_MAGIC)==MagicNumber)
      {found=true;ticket=t;break;}
   }
   if(found) WriteResult(id,"SUCCESS",IntegerToString((long)ticket));
   else WriteResult(id,"FAIL","NO_CONFIRMED_POSITION");
}
int OnInit()
{
   if(AccountInfoInteger(ACCOUNT_LOGIN)!=AllowedLogin ||
      AccountInfoString(ACCOUNT_SERVER)!=AllowedServer)
   {Print("AZZAM711: account mismatch; EA stopped.");return INIT_FAILED;}
   if(!SymbolSelect(TradeSymbol,true)){Print("Symbol unavailable");return INIT_FAILED;}
   EventSetTimer(MathMax(1,PollSeconds));
   Print("AZZAM711 SERVER loaded. Live execution=",EnableLiveTrading);
   return INIT_SUCCEEDED;
}
void OnDeinit(const int reason){EventKillTimer();}
void OnTimer(){ProcessCommand();}
void OnTick(){}
