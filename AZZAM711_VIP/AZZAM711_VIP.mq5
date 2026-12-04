#property strict
#property version "2.00"
#property description "AZZAM711_VIP local Telegram receiver - V2 development baseline - live trading disabled"

#include <Trade/Trade.mqh>
CTrade trade;
input long AllowedLogin=28913565;
input string AllowedServer="Weltrade-Real";
input string TradeSymbol="XAUUSD";
input double FixedLot=0.01;
input int PollSeconds=2;
input long MagicNumber=7112026;
input bool EnableLiveTrading=false;
input int DirectTPPoints=1000;
input int DirectSLPoints=1000;
input int MaxDeviationPoints=30;
string BaseURL="http://127.0.0.1:8080";
bool paused=false;\nstring GV(string key,ulong ticket){return "AZZAM711_"+key+"_"+(string)ticket;}\nbool IsMine(){return PositionGetString(POSITION_SYMBOL)==TradeSymbol && PositionGetInteger(POSITION_MAGIC)==MagicNumber;}\n

string JsonString(string s,string key)
{
 string k="\"" + key + "\""; int p=StringFind(s,k); if(p<0)return "";
 p=StringFind(s,":",p); if(p<0)return ""; p++;
 while(p<StringLen(s) && (StringGetCharacter(s,p)==' ' || StringGetCharacter(s,p)=='"')) p++;
 int e=StringFind(s,"\"",p); if(e<0)e=StringFind(s,",",p); if(e<0)e=StringFind(s,"}",p);
 if(e<0)return ""; return StringSubstr(s,p,e-p);
}
double JsonNumber(string s,string key,double def)
{
 string v=JsonString(s,key); if(v=="")return def; return StringToDouble(v);
}
bool PostAck(string chat,bool ok,ulong ticket,string msg)
{
 string body="{\"chat_id\":\"" + chat + "\",\"success\":"+(ok?"true":"false")+",\"ticket\":"+IntegerToString((long)ticket)+",\"message\":\"" + msg + "\"}";
 char data[],result[]; StringToCharArray(body,data,0,WHOLE_ARRAY,CP_UTF8);
 string headers="Content-Type: application/json\r\n"; char out[];
 int code=WebRequest("POST",BaseURL+"/bridge/ack",headers,5000,data,out,headers);
 return code>=200 && code<300;
}
void Poll()
{
 char result[],data[]; string headers;
 int code=WebRequest("GET",BaseURL+"/bridge/next","",4000,data,result,headers);
 if(code!=200)return;
 string s=CharArrayToString(result,0,-1,CP_UTF8);
 if(StringFind(s,"\"command\":null")>=0)return;
 string action=JsonString(s,"action"),chat=JsonString(s,"chat_id");
 double vol=JsonNumber(s,"volume",FixedLot); bool ok=false; ulong ticket=0; string message="تعذر التنفيذ";
 if(action=="BUY" || action=="SELL")
 {
  if(!EnableLiveTrading) message="التداول الحقيقي معطل في إعدادات EA";
  else if(AccountInfoInteger(ACCOUNT_LOGIN)!=AllowedLogin || AccountInfoString(ACCOUNT_SERVER)!=AllowedServer) message="الحساب أو السيرفر غير مطابق";
  else if(_Symbol!=TradeSymbol) message="شغّل EA على شارت XAUUSD";
  else if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED)) message="فعّل Algo Trading وسماح التداول";
  else
  {
   trade.SetExpertMagicNumber(MagicNumber); trade.SetDeviationInPoints(MaxDeviationPoints);
   double ask=SymbolInfoDouble(TradeSymbol,SYMBOL_ASK),bid=SymbolInfoDouble(TradeSymbol,SYMBOL_BID),pt=SymbolInfoDouble(TradeSymbol,SYMBOL_POINT);
   int digits=(int)SymbolInfoInteger(TradeSymbol,SYMBOL_DIGITS);
   double sl=0,tp=0; bool sent=false;
   if(action=="BUY"){sl=NormalizeDouble(ask-DirectSLPoints*pt,digits);tp=NormalizeDouble(ask+DirectTPPoints*pt,digits);sent=trade.Buy(vol,TradeSymbol,0,sl,tp,"AZZAM711_VIP");}
   else {sl=NormalizeDouble(bid+DirectSLPoints*pt,digits);tp=NormalizeDouble(bid-DirectTPPoints*pt,digits);sent=trade.Sell(vol,TradeSymbol,0,sl,tp,"AZZAM711_VIP");}
   uint rc=trade.ResultRetcode();
   ok=sent && (rc==TRADE_RETCODE_DONE || rc==TRADE_RETCODE_DONE_PARTIAL);
   if(ok){ticket=trade.ResultDeal();message="تم تأكيد التنفيذ من خادم التداول";} else message=trade.ResultRetcodeDescription();
  }
 }
 else if(action=="CLOSE_ALL")
 {
  if(!EnableLiveTrading) message="التداول الحقيقي معطل";
  else if(AccountInfoInteger(ACCOUNT_LOGIN)!=AllowedLogin || AccountInfoString(ACCOUNT_SERVER)!=AllowedServer) message="الحساب أو السيرفر غير مطابق";
  else {ok=true; for(int i=PositionsTotal()-1;i>=0;i--){ulong t=PositionGetTicket(i); if(t>0 && PositionGetString(POSITION_SYMBOL)==TradeSymbol && PositionGetInteger(POSITION_MAGIC)==MagicNumber){if(!trade.PositionClose(t))ok=false;}} message=ok?"تم إغلاق صفقات AZZAM711_VIP":"تعذر إغلاق بعض الصفقات";}
 }
 else message="الأمر غير مدعوم في EA الحالي";
 PostAck(chat,ok,ticket,message);
}

void ManageTargets()
{
 for(int i=PositionsTotal()-1;i>=0;i--)
 {
  ulong ticket=PositionGetTicket(i); if(ticket==0 || !IsMine()) continue;
  string cmt=PositionGetString(POSITION_COMMENT);
  // Target levels are stored per ticket when the signal order is created.
  string k1=GV("TP1",ticket),k2=GV("TP2",ticket),ks=GV("STAGE",ticket);
  if(!GlobalVariableCheck(k1) || !GlobalVariableCheck(k2)) continue;
  double tp1=GlobalVariableGet(k1),tp2=GlobalVariableGet(k2);
  int stage=(int)(GlobalVariableCheck(ks)?GlobalVariableGet(ks):0);
  ENUM_POSITION_TYPE type=(ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
  double bid=SymbolInfoDouble(TradeSymbol,SYMBOL_BID),ask=SymbolInfoDouble(TradeSymbol,SYMBOL_ASK);
  double currentSL=PositionGetDouble(POSITION_SL),currentTP=PositionGetDouble(POSITION_TP);
  bool hit1=(type==POSITION_TYPE_BUY?bid>=tp1:ask<=tp1);
  bool hit2=(type==POSITION_TYPE_BUY?bid>=tp2:ask<=tp2);
  if(stage<1 && hit1)
  {
   double newSL=tp1;
   if(trade.PositionModify(ticket,newSL,currentTP))
   { GlobalVariableSet(ks,1); Print("AZZAM711 TP1 reached: SL moved to TP1. Full volume retained. Ticket=",ticket); }
  }
  if(stage<2 && hit2)
  {
   double newSL=tp2;
   if(trade.PositionModify(ticket,newSL,currentTP))
   { GlobalVariableSet(ks,2); Print("AZZAM711 TP2 reached: SL moved to TP2. Full volume retained. Ticket=",ticket); }
  }
 }
}
bool Guard(string &message)
{
 if(!EnableLiveTrading){message="التداول معطل بأمان في إعدادات EA";return false;}
 if(AccountInfoInteger(ACCOUNT_LOGIN)!=AllowedLogin || AccountInfoString(ACCOUNT_SERVER)!=AllowedServer){message="الحساب أو الخادم غير مطابق";return false;}
 if(_Symbol!=TradeSymbol){message="اربط المستشار على XAUUSD";return false;}
 if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED)){message="التداول الآلي غير مسموح";return false;}
 return true;
}
\nint OnInit()
{
 if(_Symbol!=TradeSymbol) Print("تنبيه: اربط EA على شارت ",TradeSymbol);
 if(!EventSetTimer(MathMax(1,PollSeconds))) return INIT_FAILED;
 Print("AZZAM711_VIP receiver ready. EnableLiveTrading=",EnableLiveTrading);
 return INIT_SUCCEEDED;
}
void OnDeinit(const int reason){EventKillTimer();}
void OnTimer(){ManageTargets();Poll();}
