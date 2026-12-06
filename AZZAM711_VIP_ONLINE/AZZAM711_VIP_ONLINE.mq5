#property strict
#property version "2.00"
#property description "AZZAM_711_VIP MT5 receiver - multi-command and stop-protection manager"
#include <Trade/Trade.mqh>
CTrade trade;
input long AllowedLogin=28913565;
input string AllowedServer="Weltrade-Real";
input string TradeSymbol="XAUUSD";
input double FixedLot=0.01;
input int PollSeconds=1;
input long MagicNumber=7112026;
input bool EnableLiveTrading=true;
input int DirectTPPoints=1000;
input int DirectSLPoints=1000;
input int MaxDeviationPoints=30;
input string BaseURL="https://REPLACE-WITH-YOUR-HTTPS-DOMAIN";
input string BridgeApiKey="REPLACE_WITH_THE_SAME_RANDOM_API_KEY";
bool IsConnected=false;

string JStr(string s,string key)
{
 string k="\"" + key + "\""; int p=StringFind(s,k); if(p<0)return "";
 p=StringFind(s,":",p); if(p<0)return ""; p++;
 while(p<StringLen(s) && (StringGetCharacter(s,p)==' ' || StringGetCharacter(s,p)=='\"'))p++;
 int e=StringFind(s,"\"",p); if(e<0)e=StringFind(s,",",p); if(e<0)e=StringFind(s,"}",p);
 if(e<0)return ""; return StringSubstr(s,p,e-p);
}
bool JBool(string s,string key)
{
 string k="\"" + key + "\""; int p=StringFind(s,k); if(p<0)return false;
 p=StringFind(s,":",p); if(p<0)return false; p++;
 while(p<StringLen(s) && (StringGetCharacter(s,p)==' ' || StringGetCharacter(s,p)=='\t'))p++;
 return StringSubstr(s,p,4)=="true";
}
string JsonEscape(string v)
{
 StringReplace(v,"\\","\\\\");
 StringReplace(v,"\"","\\\"");
 StringReplace(v,"\r","\\r");
 StringReplace(v,"\n","\\n");
 StringReplace(v,"\t","\\t");
 return v;
}
double JNum(string s,string key,double def=0)
{
 string k="\"" + key + "\""; int p=StringFind(s,k); if(p<0)return def;
 p=StringFind(s,":",p); if(p<0)return def; p++;
 while(p<StringLen(s) && (StringGetCharacter(s,p)==' ' || StringGetCharacter(s,p)=='\t'))p++;
 int e=p; while(e<StringLen(s) && StringGetCharacter(s,e)!=',' && StringGetCharacter(s,e)!='}' && StringGetCharacter(s,e)!='\n' && StringGetCharacter(s,e)!='\r')e++;
 string v=StringSubstr(s,p,e-p); StringTrimLeft(v); StringTrimRight(v);
 if(v=="")return def; return StringToDouble(v);
}
string GV(string prefix,ulong ticket){return "A711_"+prefix+"_"+IntegerToString((long)ticket);}
bool AccountOK()
{
 return (AccountInfoInteger(ACCOUNT_LOGIN)==AllowedLogin && AccountInfoString(ACCOUNT_SERVER)==AllowedServer);
}
bool TradingAllowed()
{
 return EnableLiveTrading && AccountOK() && _Symbol==TradeSymbol && TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && MQLInfoInteger(MQL_TRADE_ALLOWED);
}
bool TradeOK(bool sent)
{
 uint r=trade.ResultRetcode();
 return sent && (r==TRADE_RETCODE_DONE || r==TRADE_RETCODE_PLACED || r==TRADE_RETCODE_DONE_PARTIAL || r==TRADE_RETCODE_NO_CHANGES);
}
void Ack(string chat,bool ok,ulong ticket,long command_id,string message)
{
 string safe=JsonEscape(message);
 string body="{\"chat_id\":\""+JsonEscape(chat)+"\",\"success\":"+(ok?"true":"false")+",\"ticket\":"+IntegerToString((long)ticket)+",\"command_id\":"+IntegerToString(command_id)+",\"message\":\""+safe+"\"}";
 char data[],result[];
 int copied=StringToCharArray(body,data,0,WHOLE_ARRAY,CP_UTF8);
 if(copied>0)ArrayResize(data,copied-1); // Exclude the terminating NUL byte from JSON.
 string request_headers="Content-Type: application/json\r\nX-API-Key: "+BridgeApiKey+"\r\n",response_headers="";
 ResetLastError();
 int code=WebRequest("POST",BaseURL+"/bridge/ack",request_headers,5000,data,result,response_headers);
 int err=GetLastError();
 if(code<200 || code>=300)
 {
  string response_text=CharArrayToString(result,0,-1,CP_UTF8);
  Print("AZZAM_711_VIP ACK failed HTTP=",code," error=",err," response=",response_text);
 }
}
bool SelectOwned(ulong t)
{
 if(!PositionSelectByTicket(t))return false;
 return PositionGetString(POSITION_SYMBOL)==TradeSymbol && PositionGetInteger(POSITION_MAGIC)==MagicNumber;
}
ulong LatestPosition()
{
 ulong best=0; long newest=0;
 for(int i=PositionsTotal()-1;i>=0;i--)
 {
  ulong t=PositionGetTicket(i); if(t==0 || !SelectOwned(t))continue;
  long tm=PositionGetInteger(POSITION_TIME_MSC); if(tm>=newest){newest=tm;best=t;}
 }
 return best;
}
bool SetSLTP(ulong t,double sl,double tp)
{
 if(!SelectOwned(t))return false;
 bool sent=trade.PositionModify(t,sl,tp); return TradeOK(sent);
}
void SetMultiLevels(ulong t,double a,double b,double c)
{
 if(t==0)return;
 if(a>0)GlobalVariableSet(GV("TP1",t),a);
 if(b>0)GlobalVariableSet(GV("TP2",t),b);
 if(c>0)GlobalVariableSet(GV("TP3",t),c);

}
void ManageTargets()
{
 for(int i=PositionsTotal()-1;i>=0;i--)
 {
  ulong t=PositionGetTicket(i); if(t==0 || !SelectOwned(t))continue;
  double a=GlobalVariableGet(GV("TP1",t)),b=GlobalVariableGet(GV("TP2",t)),c=GlobalVariableGet(GV("TP3",t));
  if(a<=0 && b<=0 && c<=0)continue;
  long type=PositionGetInteger(POSITION_TYPE);
  double bid=SymbolInfoDouble(TradeSymbol,SYMBOL_BID),ask=SymbolInfoDouble(TradeSymbol,SYMBOL_ASK);
  bool hit3=(c>0 && ((type==POSITION_TYPE_BUY && bid>=c)||(type==POSITION_TYPE_SELL && ask<=c)));
  if(hit3)
  {
   if(TradingAllowed() && TradeOK(trade.PositionClose(t)))
   {
    Print("🏆 AZZAM_711_VIP TP3 reached; full remaining position closed. Ticket=",t);
    GlobalVariableDel(GV("TP1",t));GlobalVariableDel(GV("TP2",t));GlobalVariableDel(GV("TP3",t));GlobalVariableDel(GV("S1",t));GlobalVariableDel(GV("S2",t));
   }
   continue;
  }
  double target=0; bool first=false;
  if(a>0 && GlobalVariableGet(GV("S1",t))==0 && ((type==POSITION_TYPE_BUY && bid>=a)||(type==POSITION_TYPE_SELL && ask<=a))){target=a;first=true;}
  else if(b>0 && GlobalVariableGet(GV("S2",t))==0 && ((type==POSITION_TYPE_BUY && bid>=b)||(type==POSITION_TYPE_SELL && ask<=b))){target=b;first=false;}
  if(target>0 && TradingAllowed())
  {
   double oldtp=PositionGetDouble(POSITION_TP);
   if(SetSLTP(t,target,oldtp))
   {
    if(first)GlobalVariableSet(GV("S1",t),1);else GlobalVariableSet(GV("S2",t),1);
    Print(first?"🎯 TP1 reached; SL moved to TP1, full volume remains. Ticket=":"🎯 TP2 reached; SL moved to TP2, full volume remains. Ticket=",t);
   }
  }
 }
}
bool ModifyMany(bool slmode,double price,int direction=0)
{
 int count=0,failed=0;
 for(int i=PositionsTotal()-1;i>=0;i--)
 {
  ulong t=PositionGetTicket(i); if(t==0 || !SelectOwned(t))continue;
  long ty=PositionGetInteger(POSITION_TYPE);
  if(direction==1 && ty!=POSITION_TYPE_BUY)continue;
  if(direction==-1 && ty!=POSITION_TYPE_SELL)continue;
  double sl=PositionGetDouble(POSITION_SL),tp=PositionGetDouble(POSITION_TP);
  if(slmode)sl=price;else tp=price;
  count++; if(!SetSLTP(t,sl,tp))failed++;
 }
 return count>0 && failed==0;
}
void Poll()
{
 char result[],data[]; string headers; ResetLastError();
 string request_headers="X-API-Key: "+BridgeApiKey+"\r\n";
 int code=WebRequest("GET",BaseURL+"/bridge/next",request_headers,4000,data,result,headers);
 if(code!=200){static datetime last=0;if(TimeLocal()-last>=10){Print("AZZAM_711_VIP bridge request failed HTTP=",code," LastError=",GetLastError());last=TimeLocal();}return;}
 if(!IsConnected){Print("AZZAM711 VIP ONLINE connected to HTTPS bridge: ",BaseURL);IsConnected=true;}
 string s=CharArrayToString(result,0,-1,CP_UTF8);
 if(StringFind(s,"\"command\":null")>=0)return;
 string action=JStr(s,"action"),chat=JStr(s,"chat_id"),msg=""; bool ok=false; ulong ticket=0;
 double vol=JNum(s,"volume",FixedLot),price=JNum(s,"price",0),sl=JNum(s,"sl",0),tp=JNum(s,"tp",0);
 double tp1=JNum(s,"tp1",0),tp2=JNum(s,"tp2",0),tp3=JNum(s,"tp3",0);
 ulong target=(ulong)JNum(s,"position_ticket",0);
 long command_id=(long)JNum(s,"command_id",JNum(s,"id",0));
 if(command_id>0 && GlobalVariableCheck("A711_CMD_"+IntegerToString(command_id))) { Ack(chat,false,0,command_id,"⚠️ تم استلام هذا الأمر سابقاً؛ منع الناسخ تكرار تنفيذه."); return; }
 if(command_id>0) GlobalVariableSet("A711_CMD_"+IntegerToString(command_id),(double)TimeCurrent());
 trade.SetExpertMagicNumber(MagicNumber);trade.SetDeviationInPoints(MaxDeviationPoints);
 if(action=="STATUS")
 {
  int buys=0,sells=0;double floating=0;
  for(int i=PositionsTotal()-1;i>=0;i--){ulong t=PositionGetTicket(i);if(t>0&&SelectOwned(t)){if(PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY)buys++;else sells++;floating+=PositionGetDouble(POSITION_PROFIT);}}
  ok=true;msg=StringFormat("📊 حالة الصفقات المفتوحة\n🟢 الشراء: %d\n🔴 البيع: %d\n📌 الإجمالي: %d\n💰 العائم: %.2f",buys,sells,buys+sells,floating);
 }
 else if(action=="ACCOUNT_INFO")
 {
  ok=true;msg=StringFormat("💳 الرصيد: %.2f\n💰 Equity: %.2f\n📈 الهامش المتاح: %.2f",AccountInfoDouble(ACCOUNT_BALANCE),AccountInfoDouble(ACCOUNT_EQUITY),AccountInfoDouble(ACCOUNT_MARGIN_FREE));
 }
 else if(action=="REPORT")
 {
  if(!HistorySelect(0,TimeCurrent())){msg="تعذر قراءة سجل الصفقات.";}
  else {int wins=0,loss=0,total=0;double net=0;for(int i=0;i<HistoryDealsTotal();i++){ulong d=HistoryDealGetTicket(i);if(d==0||HistoryDealGetString(d,DEAL_SYMBOL)!=TradeSymbol||HistoryDealGetInteger(d,DEAL_MAGIC)!=MagicNumber||HistoryDealGetInteger(d,DEAL_ENTRY)!=DEAL_ENTRY_OUT)continue;double p=HistoryDealGetDouble(d,DEAL_PROFIT)+HistoryDealGetDouble(d,DEAL_SWAP)+HistoryDealGetDouble(d,DEAL_COMMISSION);net+=p;total++;if(p>=0)wins++;else loss++;}ok=true;msg=StringFormat("📊 تقرير الصفقات\n📅 اليوم/الفترة منذ بداية السجل\n✅ الرابحة: %d\n❌ الخاسرة: %d\n📌 الإجمالي: %d\n💰 الصافي: %.2f",wins,loss,total,net);}
 }
 else if(action=="BUY"||action=="SELL")
 {
  if(!TradingAllowed())msg="❌ التداول غير متاح: تحقق من EnableLiveTrading والحساب والسماح.";
  else
  {
   double ask=SymbolInfoDouble(TradeSymbol,SYMBOL_ASK),bid=SymbolInfoDouble(TradeSymbol,SYMBOL_BID),pt=SymbolInfoDouble(TradeSymbol,SYMBOL_POINT);
   int dg=(int)SymbolInfoInteger(TradeSymbol,SYMBOL_DIGITS);bool direct=JBool(s,"direct");
   if(direct){sl=(action=="BUY"?ask-DirectSLPoints*pt:bid+DirectSLPoints*pt);tp=(action=="BUY"?ask+DirectTPPoints*pt:bid-DirectTPPoints*pt);}
   if(sl>0)sl=NormalizeDouble(sl,dg);if(tp>0)tp=NormalizeDouble(tp,dg);
   bool sent=(action=="BUY"?trade.Buy(vol,TradeSymbol,0,sl,(tp1>0?0:tp),"AZZAM_711_VIP"):trade.Sell(vol,TradeSymbol,0,sl,(tp1>0?0:tp),"AZZAM_711_VIP"));
   ok=TradeOK(sent);ticket=LatestPosition();
   if(ok && tp1>0){SetMultiLevels(ticket,tp1,tp2,tp3);if(ticket>0)SetSLTP(ticket,sl,0);}
   msg=ok?"✅ تم تفعيل الصفقة بنجاح\n🆔 رقم الصفقة: "+IntegerToString((long)ticket):"❌ تعذر تفعيل الصفقة: "+trade.ResultRetcodeDescription();
  }
 }
 else if(action=="PENDING_BUY"||action=="PENDING_SELL")
 {
  if(!TradingAllowed())msg="❌ التداول غير متاح أو الحساب غير مطابق.";
  else
  {
   double entry=JNum(s,"entry",0);bool sent=false;
   if(entry<=0)msg="سعر الأمر المعلق غير صحيح.";
   else if(action=="PENDING_BUY")sent=(entry<SymbolInfoDouble(TradeSymbol,SYMBOL_ASK)?trade.BuyLimit(vol,entry,TradeSymbol,sl,tp):trade.BuyStop(vol,entry,TradeSymbol,sl,tp));
   else sent=(entry>SymbolInfoDouble(TradeSymbol,SYMBOL_BID)?trade.SellLimit(vol,entry,TradeSymbol,sl,tp):trade.SellStop(vol,entry,TradeSymbol,sl,tp));
   ok=TradeOK(sent);ticket=trade.ResultOrder();msg=ok?"⏳ تم تفعيل الأمر المعلق بنجاح.\n🆔 رقم الأمر: "+IntegerToString((long)ticket):"❌ تعذر تنفيذ الأمر المعلق: "+trade.ResultRetcodeDescription();
  }
 }
 else if(action=="MODIFY_SL"||action=="MODIFY_TP"||action=="MOVE_SL_PRICE"||action=="MOVE_SL_ENTRY"||action=="PROTECT_POSITION"||action=="SET_TP1"||action=="SET_TP2"||action=="SET_TP3"||action=="CLOSE_POSITION")
 {
  if(!TradingAllowed())msg="❌ التداول غير متاح أو الحساب غير مطابق.";
  else if(!SelectOwned(target))msg="⚠️ رقم الصفقة غير موجود أو لا تخص الناسخ.";
  else
  {
   long ty=PositionGetInteger(POSITION_TYPE);double oldsl=PositionGetDouble(POSITION_SL),oldtp=PositionGetDouble(POSITION_TP);
   if(action=="CLOSE_POSITION")ok=TradeOK(trade.PositionClose(target));
   else if(action=="MOVE_SL_ENTRY"||action=="PROTECT_POSITION"){price=PositionGetDouble(POSITION_PRICE_OPEN);ok=SetSLTP(target,price,oldtp);}
   else if(action=="MODIFY_SL"||action=="MOVE_SL_PRICE")ok=(price>0 && SetSLTP(target,price,oldtp));
   else if(action=="MODIFY_TP")ok=(price>0 && SetSLTP(target,oldsl,price));
   else
   {
    double a=GlobalVariableGet(GV("TP1",target)),b=GlobalVariableGet(GV("TP2",target)),c=GlobalVariableGet(GV("TP3",target));
    if(action=="SET_TP1")a=price;if(action=="SET_TP2")b=price;if(action=="SET_TP3")c=price;
    SetMultiLevels(target,a,b,c);ok=price>0;
   }
   ticket=target;msg=ok?"✅ تم تنفيذ أمر الصفقة وتأكيده من MT5.\n🆔 رقم الصفقة: "+IntegerToString((long)ticket):"❌ تعذر تنفيذ الأمر: "+trade.ResultRetcodeDescription();
  }
 }
 else if(action=="MODIFY_ALL_SL"||action=="MODIFY_ALL_TP")
 {if(!TradingAllowed())msg="❌ التداول غير متاح.";else{ok=ModifyMany(action=="MODIFY_ALL_SL",price);msg=ok?"✅ تم تعديل جميع الصفقات بنجاح.":"❌ لم يتم تعديل جميع الصفقات أو لا توجد صفقات.";} }
 else if(action=="CLOSE_ALL"||action=="CLOSE_BUYS"||action=="CLOSE_SELLS")
 {
  if(!TradingAllowed())msg="❌ التداول غير متاح.";
  else{int n=0,fail=0;for(int i=PositionsTotal()-1;i>=0;i--){ulong t=PositionGetTicket(i);if(t==0||!SelectOwned(t))continue;long ty=PositionGetInteger(POSITION_TYPE);if(action=="CLOSE_BUYS"&&ty!=POSITION_TYPE_BUY)continue;if(action=="CLOSE_SELLS"&&ty!=POSITION_TYPE_SELL)continue;n++;if(!TradeOK(trade.PositionClose(t)))fail++;}ok=n>0&&fail==0;msg=ok?"✅ تم إغلاق الصفقات المحددة بنجاح.":"⚠️ لا توجد صفقات مطابقة أو تعذر إغلاق بعضها.";}
 }
 else if(action=="CANCEL_PENDING"||action=="CANCEL_ALL_PENDING")
 {
  if(!TradingAllowed())msg="❌ التداول غير متاح.";
  else{int n=0,fail=0;for(int i=OrdersTotal()-1;i>=0;i--){ulong o=OrderGetTicket(i);if(o==0||OrderGetString(ORDER_SYMBOL)!=TradeSymbol||OrderGetInteger(ORDER_MAGIC)!=MagicNumber)continue;if(action=="CANCEL_PENDING"&&o!=target)continue;n++;if(!TradeOK(trade.OrderDelete(o)))fail++;}ok=n>0&&fail==0;msg=ok?"🚫 تم إلغاء الأمر المعلق بنجاح.":"⚠️ لا توجد أوامر معلقة مطابقة أو تعذر الإلغاء.";}
 }
 else if(action=="PROTECT_ALL")
 {if(!TradingAllowed())msg="❌ التداول غير متاح.";else{int n=0,fail=0;for(int i=PositionsTotal()-1;i>=0;i--){ulong t=PositionGetTicket(i);if(t==0||!SelectOwned(t))continue;n++;double op=PositionGetDouble(POSITION_PRICE_OPEN);if(!SetSLTP(t,op,PositionGetDouble(POSITION_TP)))fail++;}ok=n>0&&fail==0;msg=ok?"💰 تم نقل استوبات جميع الصفقات إلى نقطة الدخول.":"⚠️ لم يتم تأمين جميع الصفقات.";} }
 else msg="❌ الأمر غير معروف أو غير مدعوم في نسخة EA.";
 Ack(chat,ok,ticket,command_id,msg);
}
void OnTimer(){ManageTargets();Poll();}
int OnInit()
{
 if(_Symbol!=TradeSymbol)Print("تنبيه: اربط EA على شارت ",TradeSymbol);
 if(!EventSetTimer(MathMax(1,PollSeconds)))return INIT_FAILED;
 Print("AZZAM_711_VIP receiver v1 ready. EnableLiveTrading=",EnableLiveTrading);
 return INIT_SUCCEEDED;
}
void OnDeinit(const int reason){EventKillTimer();}
