//+------------------------------------------------------------------+
//| VIP_XAUUSD.mq5 - VIP XAUUSD authenticated MT5 receiver           |
//| Live execution is OFF by default. Verify all inputs before use.   |
//+------------------------------------------------------------------+
#property strict
#property version "1.00"
#property description "VIP XAUUSD MT5 queue receiver"

#include <Trade/Trade.mqh>
CTrade trade;

input string BridgeBaseUrl = "http://127.0.0.1:8080";
input string BridgeSecret = "";
input long RequiredAccountLogin = 28913565;
input string RequiredServer = "Weltrade-Real";
input string TradeSymbol = "XAUUSD";
input double TradeVolume = 0.01;
input int PollSeconds = 2;
input int MaxSpreadPoints = 100;
input int MaxDeviationPoints = 30;
input ulong MagicNumber = 7112026;
input bool EnableLiveTrading = false;
input bool OnePositionAtATime = true;

string JsonString(const string json,const string key)
{
   string needle="\"" + key + "\"";
   int p=StringFind(json,needle); if(p<0) return "";
   p=StringFind(json,":",p+StringLen(needle)); if(p<0) return "";
   p++; while(p<StringLen(json) && (StringGetCharacter(json,p)==' ' || StringGetCharacter(json,p)=='\t')) p++;
   if(p>=StringLen(json) || StringGetCharacter(json,p)!='"') return "";
   p++; string out=""; bool esc=false;
   for(int i=p;i<StringLen(json);i++)
   {
      ushort c=StringGetCharacter(json,i);
      if(esc){out+=ShortToString(c);esc=false;continue;}
      if(c=='\\'){esc=true;continue;}
      if(c=='"') break;
      out+=ShortToString(c);
   }
   return out;
}

double JsonNumber(const string json,const string key)
{
   string needle="\"" + key + "\"";
   int p=StringFind(json,needle); if(p<0) return 0;
   p=StringFind(json,":",p+StringLen(needle)); if(p<0) return 0;
   p++; while(p<StringLen(json) && (StringGetCharacter(json,p)==' ' || StringGetCharacter(json,p)=='\t')) p++;
   int e=p;
   while(e<StringLen(json))
   {
      ushort c=StringGetCharacter(json,e);
      if((c>='0' && c<='9') || c=='-' || c=='+' || c=='.') e++; else break;
   }
   if(e<=p) return 0;
   return StringToDouble(StringSubstr(json,p,e-p));
}

bool Authorized()
{
   return (AccountInfoInteger(ACCOUNT_LOGIN)==RequiredAccountLogin &&
           AccountInfoString(ACCOUNT_SERVER)==RequiredServer &&
           _Symbol==TradeSymbol);
}

bool HttpGet(const string path,string &body)
{
   char data[],result[]; string headers_out;
   ArrayResize(data,0);
   string headers="Authorization: Bearer "+BridgeSecret+"\r\nCache-Control: no-cache\r\n";
   ResetLastError();
   int code=WebRequest("GET",BridgeBaseUrl+path,headers,8000,data,result,headers_out);
   if(code!=200){Print("VIP GET failed code=",code," err=",GetLastError());return false;}
   body=CharArrayToString(result,0,-1,CP_UTF8); return true;
}

bool HttpAck(const string id,const string status,const string message)
{
   string payload="{\"id\":\""+id+"\",\"status\":\""+status+"\",\"message\":\""+message+"\"}";
   char data[],result[]; string headers_out;
   int n=StringToCharArray(payload,data,0,WHOLE_ARRAY,CP_UTF8);
   if(n>0) ArrayResize(data,n-1);
   string headers="Authorization: Bearer "+BridgeSecret+"\r\nContent-Type: application/json\r\n";
   ResetLastError();
   int code=WebRequest("POST",BridgeBaseUrl+"/bridge/ack",headers,8000,data,result,headers_out);
   if(code!=200){Print("VIP ACK failed code=",code," err=",GetLastError());return false;}
   return true;
}
bool HasVipPosition()
{
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong ticket=PositionGetTicket(i);
      if(ticket>0 && PositionGetString(POSITION_SYMBOL)==TradeSymbol &&
         (ulong)PositionGetInteger(POSITION_MAGIC)==MagicNumber) return true;
   }
   return false;
}

void ProcessQueue()
{
   string body;
   if(!HttpGet("/bridge/next",body)) return;
   string id=JsonString(body,"id");
   if(id=="") return;
   string gv="VIP_DONE_"+IntegerToString((long)StringToInteger(StringSubstr(id,StringFind(id,":")+1)));
   if(GlobalVariableCheck(gv)){HttpAck(id,"SUCCESS","تم قبول الأمر في MT5.");return;}

   int p=StringFind(body,"\"command\"");
   if(p<0){Print("VIP malformed queue response");return;}
   string cmd=StringSubstr(body,p);
   string action=JsonString(cmd,"action");
   string symbol=JsonString(cmd,"symbol");
   string side=JsonString(cmd,"side");
   if(symbol!=TradeSymbol || action!="OPEN" || (side!="BUY" && side!="SELL"))
   {Print("VIP rejected unsupported command ",id);GlobalVariableSet(gv,TimeCurrent());HttpAck(id,"FAILED","تم رفض الأمر أو لم تكتمل بيانات الصفقة.");return;}

   if(!EnableLiveTrading)
   {Print("VIP live trading disabled; no order sent. Queue held.");return;}
   if(!Authorized())
   {Print("VIP BLOCKED: account/server/chart mismatch.");return;}
   if(TradeVolume<=0 || !SymbolSelect(TradeSymbol,true)) return;
   if(OnePositionAtATime && HasVipPosition())
   {Print("VIP blocked: existing VIP position.");return;}

   double entry=JsonNumber(cmd,"entry");
   double sl=JsonNumber(cmd,"stop_loss");
   double tp=JsonNumber(cmd,"target");
   if(entry<=0 || sl<=0 || tp<=0) {Print("VIP rejected incomplete levels.");GlobalVariableSet(gv,TimeCurrent());HttpAck(id,"FAILED","تم رفض الأمر أو لم تكتمل بيانات الصفقة.");return;}

   MqlTick tick;
   if(!SymbolInfoTick(TradeSymbol,tick)) return;
   double point=SymbolInfoDouble(TradeSymbol,SYMBOL_POINT);
   if(point<=0 || (tick.ask-tick.bid)/point>MaxSpreadPoints)
   {Print("VIP blocked: spread too high.");return;}

   int digits=(int)SymbolInfoInteger(TradeSymbol,SYMBOL_DIGITS);
   entry=NormalizeDouble(entry,digits); sl=NormalizeDouble(sl,digits); tp=NormalizeDouble(tp,digits);
   if(side=="BUY" && !(sl<entry && entry<tp)) {Print("VIP invalid BUY levels.");GlobalVariableSet(gv,TimeCurrent());HttpAck(id,"FAILED","تم رفض الأمر أو لم تكتمل بيانات الصفقة.");return;}
   if(side=="SELL" && !(tp<entry && entry<sl)) {Print("VIP invalid SELL levels.");GlobalVariableSet(gv,TimeCurrent());HttpAck(id,"FAILED","تم رفض الأمر أو لم تكتمل بيانات الصفقة.");return;}

   trade.SetExpertMagicNumber(MagicNumber);
   trade.SetDeviationInPoints(MaxDeviationPoints);
   trade.SetTypeFillingBySymbol(TradeSymbol);
   bool sent=false;
   string comment="VIP "+id;
   if(side=="BUY")
   {
      if(entry<tick.ask) sent=trade.BuyLimit(TradeVolume,entry,TradeSymbol,sl,tp,ORDER_TIME_GTC,0,comment);
      else if(entry>tick.ask) sent=trade.BuyStop(TradeVolume,entry,TradeSymbol,sl,tp,ORDER_TIME_GTC,0,comment);
      else {Print("VIP entry equals market; signal not submitted.");return;}
   }
   else
   {
      if(entry>tick.bid) sent=trade.SellLimit(TradeVolume,entry,TradeSymbol,sl,tp,ORDER_TIME_GTC,0,comment);
      else if(entry<tick.bid) sent=trade.SellStop(TradeVolume,entry,TradeSymbol,sl,tp,ORDER_TIME_GTC,0,comment);
      else {Print("VIP entry equals market; signal not submitted.");return;}
   }
   uint rc=trade.ResultRetcode();
   if(sent && (rc==TRADE_RETCODE_DONE || rc==TRADE_RETCODE_PLACED || rc==TRADE_RETCODE_DONE_PARTIAL))
   {
      GlobalVariableSet(gv,TimeCurrent());
      Print("VIP order accepted ",side," entry=",entry," SL=",sl," TP=",tp," ticket=",trade.ResultOrder());
      HttpAck(id,"SUCCESS","تم قبول أمر الصفقة في MT5.");
   }
   else Print("VIP order failed retcode=",rc," ",trade.ResultRetcodeDescription());
}

int OnInit()
{
   if(BridgeSecret=="" || PollSeconds<1 || TradeVolume<=0) return INIT_PARAMETERS_INCORRECT;
   trade.SetExpertMagicNumber(MagicNumber);
   EventSetTimer(PollSeconds);
   Print("VIP XAUUSD receiver loaded. LiveTrading=",EnableLiveTrading,
         " login=",AccountInfoInteger(ACCOUNT_LOGIN),
         " server=",AccountInfoString(ACCOUNT_SERVER));
   return INIT_SUCCEEDED;
}
void OnDeinit(const int reason){EventKillTimer();}
void OnTimer(){ProcessQueue();}
void OnTick(){}
