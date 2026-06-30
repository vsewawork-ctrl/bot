import os
import logging
from datetime import datetime, timedelta
import feedparser
from dateutil import parser as dateparser
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler

# Enable logging
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)

# States for conversation
KEYWORD, START_DATE, END_DATE = range(3)

# ---------- RSS Feeds of Nepali news sources (free & legal) ----------
RSS_FEEDS = [
    "https://kathmandupost.com/rss",
    "https://www.onlinekhabar.com/feed",
    "https://www.setopati.com/feed",
    "https://myrepublica.nagariknetwork.com/rss",
    "https://ratopati.com/feed",
]

def fetch_news(keyword: str, start_date: datetime, end_date: datetime):
    """Fetch news from RSS feeds matching keyword and date range."""
    results = []
    keyword_lower = keyword.lower()
    for url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries:
                # Extract publication date
                pub_date = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    pub_date = datetime(*entry.published_parsed[:6])
                elif hasattr(entry, "updated_parsed") and entry.updated_parsed:
                    pub_date = datetime(*entry.updated_parsed[:6])
                else:
                    continue

                # Filter by date range
                if pub_date < start_date or pub_date > end_date:
                    continue

                # Check if keyword is in title or summary
                title = entry.get("title", "")
                summary = entry.get("summary", "")
                if keyword_lower in title.lower() or keyword_lower in summary.lower():
                    results.append({
                        "title": title,
                        "link": entry.get("link", ""),
                        "date": pub_date.strftime("%Y-%m-%d %H:%M"),
                        "source": feed.feed.get("title", url)
                    })
        except Exception as e:
            logging.error(f"Error parsing {url}: {e}")
    return results

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🇳🇵 *Nepal News Bot*\n\n"
        "I can search Nepali news by keyword and date range.\n\n"
        "Use /news to start a search, e.g., `/news kathmandu 2026-06-01 2026-06-30`\n"
        "Or just send /news and I'll ask you step by step.",
        parse_mode="Markdown"
    )

async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Entry point – parse arguments or start conversation."""
    text = update.message.text.strip()
    parts = text.split(maxsplit=1)  # Remove /news
    if len(parts) == 1:
        # No arguments – start conversation
        await update.message.reply_text("Please send me the keyword you want to search for:")
        return KEYWORD
    else:
        args = parts[1].split()
        if len(args) == 1:
            # Only keyword given
            context.user_data["keyword"] = args[0]
            await update.message.reply_text("Enter the start date (YYYY-MM-DD):")
            return START_DATE
        elif len(args) >= 3:
            # /news keyword start_date end_date
            keyword = args[0]
            try:
                start = dateparser.parse(args[1])
                end = dateparser.parse(args[2])
                end = end.replace(hour=23, minute=59, second=59)  # include whole day
            except:
                await update.message.reply_text("Invalid date format. Please use YYYY-MM-DD.")
                return ConversationHandler.END

            results = fetch_news(keyword, start, end)
            if not results:
                await update.message.reply_text("No news found for that keyword and date range.")
            else:
                reply = format_results(results)
                await update.message.reply_text(reply, parse_mode="HTML", disable_web_page_preview=True)
            return ConversationHandler.END
        else:
            await update.message.reply_text("Usage: /news keyword [start_date end_date]")
            return ConversationHandler.END

async def receive_keyword(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["keyword"] = update.message.text.strip()
    await update.message.reply_text("Enter the start date (YYYY-MM-DD):")
    return START_DATE

async def receive_start_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        date = dateparser.parse(update.message.text.strip())
        context.user_data["start_date"] = date
        await update.message.reply_text("Enter the end date (YYYY-MM-DD):")
        return END_DATE
    except:
        await update.message.reply_text("Invalid date. Please use YYYY-MM-DD format:")
        return START_DATE

async def receive_end_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        end_date = dateparser.parse(update.message.text.strip())
        end_date = end_date.replace(hour=23, minute=59, second=59)
    except:
        await update.message.reply_text("Invalid date. Please use YYYY-MM-DD format:")
        return END_DATE

    keyword = context.user_data["keyword"]
    start_date = context.user_data["start_date"]
    results = fetch_news(keyword, start_date, end_date)

    if not results:
        await update.message.reply_text("No news found for that keyword and date range.")
    else:
        reply = format_results(results)
        await update.message.reply_text(reply, parse_mode="HTML", disable_web_page_preview=True)
    return ConversationHandler.END

def format_results(results):
    """Format news items for Telegram message."""
    reply = f"📰 <b>News for your search</b>\n\n"
    for item in results[:10]:  # limit to 10 to avoid huge messages
        reply += f"<b>{item['title']}</b>\n"
        reply += f"📅 {item['date']} | {item['source']}\n"
        reply += f"🔗 <a href='{item['link']}'>Read more</a>\n\n"
    if len(results) > 10:
        reply += f"... and {len(results) - 10} more results."
    return reply

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Search cancelled.")
    return ConversationHandler.END

# ---------- Main ----------
def main():
    app = Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"]).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("news", news_command)],
        states={
            KEYWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_keyword)],
            START_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_start_date)],
            END_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_end_date)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)

    # Use webhook (Render sets PORT env variable)
    port = int(os.environ.get("PORT", 8443))
    app.run_webhook(
        listen="0.0.0.0",
        port=port,
        url_path="webhook",
        webhook_url=f"{os.environ.get('RENDER_EXTERNAL_URL')}/webhook"
    )

if __name__ == "__main__":
    main()