#property strict
#property version "1.00"
#property description "AZZAM711_VIP local Telegram receiver - safe starter"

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
bool paused=false;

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
 string k="\"" + key + "\""; int p=StringFind(s,k); if(p<0)return def;
 p=StringFind(s,":",p); if(p<0)return def; p++;
 while(p<StringLen(s) && (StringGetCharacter(s,p)==' ' || StringGetCharacter(s,p)=='\\t')) p++;
 int e=p;
 while(e<StringLen(s) && StringGetCharacter(s,e)!=',' && StringGetCharacter(s,e)!='}' && StringGetCharacter(s,e)!='\\n' && StringGetCharacter(s,e)!='\\r') e++;
 string v=StringSubstr(s,p,e-p); StringTrimLeft(v); StringTrimRight(v);
 if(v=="")return def; return StringToDouble(v);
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
 static bool connectionLogged=false;
 static datetime lastErrorLog=0;
 char result[],data[]; string headers;
 ResetLastError();
 int code=WebRequest("GET",BaseURL+"/bridge/next","",4000,data,result,headers);
 if(code!=200)
 {
  datetime now=TimeLocal();
  if(now-lastErrorLog>=10)
  {
   Print("AZZAM711_VIP bridge request failed. HTTP=",code," LastError=",GetLastError()," URL=",BaseURL);
   lastErrorLog=now;
  }
  return;
 }
 if(!connectionLogged)
 {
  Print("AZZAM711_VIP connected to local bridge: ",BaseURL);
  connectionLogged=true;
 }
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
   if(ok){ticket=trade.ResultOrder(); if(ticket==0) ticket=trade.ResultDeal(); message="تم تأكيد التنفيذ من خادم التداول";} else message=trade.ResultRetcodeDescription();
  }
 }
 else if(action=="MODIFY_SL" || action=="MODIFY_TP" || action=="CLOSE_POSITION")
 {
  ulong target=(ulong)JsonNumber(s,"position_ticket",0);
  double price=JsonNumber(s,"price",0);
  if(!EnableLiveTrading) message="التداول الحقيقي معطل";
  else if(AccountInfoInteger(ACCOUNT_LOGIN)!=AllowedLogin || AccountInfoString(ACCOUNT_SERVER)!=AllowedServer) message="الحساب أو السيرفر غير مطابق";
  else if(target==0) message="رقم الصفقة غير صحيح";
  else if(!PositionSelectByTicket(target)) message="لم يتم العثور على الصفقة المطلوبة";
  else if(PositionGetString(POSITION_SYMBOL)!=TradeSymbol || PositionGetInteger(POSITION_MAGIC)!=MagicNumber) message="الصفقة لا تخص AZZAM711_VIP";
  else
  {
   if(action=="CLOSE_POSITION")
   {
    ok=trade.PositionClose(target);
    message=ok? "تم إرسال إغلاق الصفقة":trade.ResultRetcodeDescription();
   }
   else
   {
    double oldSL=PositionGetDouble(POSITION_SL),oldTP=PositionGetDouble(POSITION_TP);
    if(price<=0) message="السعر الجديد غير صحيح";
    else
    {
     double newSL=(action=="MODIFY_SL"?price:oldSL);
     double newTP=(action=="MODIFY_TP"?price:oldTP);
     ok=trade.PositionModify(target,newSL,newTP);
     message=ok?"تم تعديل الصفقة في MT5":trade.ResultRetcodeDescription();
    }
   }
   if(ok) ticket=target;
  }
 }
 else if(action=="CLOSE_ALL")
 {
  if(!EnableLiveTrading) message="التداول الحقيقي معطل";
  else if(AccountInfoInteger(ACCOUNT_LOGIN)!=AllowedLogin || AccountInfoString(ACCOUNT_SERVER)!=AllowedServer) message="الحساب أو السيرفر غير مطابق";
  else {int matched=0; ok=true; for(int i=PositionsTotal()-1;i>=0;i--){ulong t=PositionGetTicket(i); if(t>0 && PositionGetString(POSITION_SYMBOL)==TradeSymbol && PositionGetInteger(POSITION_MAGIC)==MagicNumber){matched++; if(!trade.PositionClose(t))ok=false;}} if(matched==0){ok=false;message="لا توجد صفقات مفتوحة."; } else message=ok?"تم إغلاق صفقات AZZAM711_VIP":"تعذر إغلاق بعض الصفقات";}
 }
 else message="الأمر غير مدعوم في EA الحالي";
 PostAck(chat,ok,ticket,message);
}
int OnInit()
{
 if(_Symbol!=TradeSymbol) Print("تنبيه: اربط EA على شارت ",TradeSymbol);
 if(!EventSetTimer(MathMax(1,PollSeconds))) return INIT_FAILED;
 Print("AZZAM711_VIP receiver ready. EnableLiveTrading=",EnableLiveTrading);
 return INIT_SUCCEEDED;
}
void OnDeinit(const int reason){EventKillTimer();}
void OnTimer(){Poll();}
