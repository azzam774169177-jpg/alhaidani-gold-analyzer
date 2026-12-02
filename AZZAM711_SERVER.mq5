//+------------------------------------------------------------------+
//| AZZAM711 SERVER - Local MT5 Receiver                              |
//+------------------------------------------------------------------+
#property strict
#property version "1.00"

#include <Trade/Trade.mqh>
CTrade trade;

input long   AllowedLogin = 28913560;
input string AllowedServer = "Weltrade-Real";
input string TradeSymbol = "XAUUSD";
input double FixedLot = 0.01;
input int    PollSeconds = 2;
input ulong  MagicNumber = 7112026;

string SignalFile = "Alhaidani\\signal.txt";
string ResultFile = "Alhaidani\\result.txt";

int OnInit()
{
   if(AccountInfoInteger(ACCOUNT_LOGIN) != AllowedLogin)
      return INIT_FAILED;

   if(StringFind(AccountInfoString(ACCOUNT_SERVER), AllowedServer) < 0)
      return INIT_FAILED;

   if(_Symbol != TradeSymbol)
      return INIT_FAILED;

   trade.SetExpertMagicNumber(MagicNumber);
   trade.SetDeviationInPoints(30);
   EventSetTimer(PollSeconds);
   Print("AZZAM711 SERVER initialized.");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
}

void OnTimer()
{
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
      return;

   int h = FileOpen(SignalFile, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(h == INVALID_HANDLE)
      return;

   string command = FileReadString(h);
   FileClose(h);

   if(StringLen(command) < 5)
      return;

   string parts[];
   int count = StringSplit(command, StringGetCharacter("|",0), parts);

   if(count != 5)
   {
      WriteResult("ERROR|Invalid command format");
      FileDelete(SignalFile, FILE_COMMON);
      return;
   }

   string id = parts[0];
   string side = parts[1];
   double lots = StringToDouble(parts[2]);
   double sl = StringToDouble(parts[3]);
   double tp = StringToDouble(parts[4]);

   if(lots != FixedLot)
   {
      WriteResult(id + "|ERROR|Lot must be 0.01");
      FileDelete(SignalFile, FILE_COMMON);
      return;
   }

   if(!SymbolSelect(TradeSymbol,true))
   {
      WriteResult(id + "|ERROR|Symbol unavailable");
      FileDelete(SignalFile, FILE_COMMON);
      return;
   }

   bool sent = false;
   if(side == "BUY")
      sent = trade.Buy(FixedLot,TradeSymbol,0,sl,tp,"AZZAM711 SERVER");
   else if(side == "SELL")
      sent = trade.Sell(FixedLot,TradeSymbol,0,sl,tp,"AZZAM711 SERVER");

   if(sent && (trade.ResultRetcode() == TRADE_RETCODE_DONE ||
               trade.ResultRetcode() == TRADE_RETCODE_PLACED))
      WriteResult(id + "|SENT|Order accepted by MT5");
   else
      WriteResult(id + "|ERROR|" + trade.ResultRetcodeDescription());

   FileDelete(SignalFile, FILE_COMMON);
}

void WriteResult(string message)
{
   int h = FileOpen(ResultFile, FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(h == INVALID_HANDLE)
      return;
   FileSeek(h,0,SEEK_END);
   FileWrite(h,message);
   FileClose(h);
}
//+------------------------------------------------------------------+
