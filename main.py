import asyncio
import asyncio
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

import asyncio
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

import os
import re
import logging
import datetime
import asyncio
import uuid
import ffmpeg
import shlex
import subprocess
from hachoir.parser import createParser
from hachoir.metadata import extractMetadata
from pyrogram import Client, filters, types

from pyrogram.types import ChatPermissions
from pyrogram.errors import UserNotParticipant, ChatAdminRequired
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from pyrogram.errors import FloodWait, MessageNotModified
import time
from database import Database
import yt_helper

from config import (
    API_ID, API_HASH, BOT_TOKEN, ADMINS, PAID_USERS,
    DEFAULT_UPLOAD_MODE, DEFAULT_SPLIT_SETTING, DEFAULT_FORMAT,
    CONTACT_ADMIN, MAX_FILE_SIZE, DOWNLOAD_PATH, TASKS
)

# DUMP CHANNEL
DUMP_CHAT_ID = -1002627919828

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create download directory if it doesn't exist
os.makedirs(DOWNLOAD_PATH, exist_ok=True)



# Initialize the bot
app = Client(
    "yt_dlp_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

# Initialize database
db = Database()

# Active downloads tracking
active_downloads = {}
#download_locks {}

# Command handlers






# Channel/Group IDs
FORCE_SUB_CHANNEL1 = os.getenv("FORCE_SUB_CHANNEL1", "Shitijbrobots")  # First channel username or ID
FORCE_SUB_CHANNEL2 = os.getenv("FORCE_SUB_CHANNEL2", "ShitijRips")  # Second channel username or ID
ADMIN_GROUP = os.getenv("ADMIN_GROUP", None)  # Admin group ID (optional)



# Function to check if user is subscribed to a channel
async def is_subscribed(client, user_id, channel_id):
    try:
        member = await client.get_chat_member(chat_id=channel_id, user_id=user_id)
        return True
    except UserNotParticipant:
        return False
    except Exception:
        return False

# Function to check subscription status for both channels
async def check_both_subscriptions(client, user_id):
    status = {
        "channel1": await is_subscribed(client, user_id, FORCE_SUB_CHANNEL1) if FORCE_SUB_CHANNEL1 else True,
        "channel2": await is_subscribed(client, user_id, FORCE_SUB_CHANNEL2) if FORCE_SUB_CHANNEL2 else True
    }
    return status

# Force subscribe function
async def force_subscribe(client, message):
    user_id = message.from_user.id
    
    if not FORCE_SUB_CHANNEL1 and not FORCE_SUB_CHANNEL2:
        return True
    
    try:
        # Check subscription status for both channels
        subscription_status = await check_both_subscriptions(client, user_id)
        
        # If subscribed to both channels, return True
        if subscription_status["channel1"] and subscription_status["channel2"]:
            return True
        
        # Prepare subscription buttons for channels user hasn't joined
        buttons = []
        
        if not subscription_status["channel1"] and FORCE_SUB_CHANNEL1:
            channel_info = await client.get_chat(FORCE_SUB_CHANNEL1)
            channel_name = channel_info.title
            channel_link = f"https://t.me/{channel_info.username}" if channel_info.username else None
            
            if channel_link:
                buttons.append([InlineKeyboardButton(f"📢 Join {channel_name}", url=channel_link)])
        
        if not subscription_status["channel2"] and FORCE_SUB_CHANNEL2:
            channel_info = await client.get_chat(FORCE_SUB_CHANNEL2)
            channel_name = channel_info.title
            channel_link = f"https://t.me/{channel_info.username}" if channel_info.username else None
            
            if channel_link:
                buttons.append([InlineKeyboardButton(f"📢 Join {channel_name}", url=channel_link)])
        
        if buttons:
            buttons.append([InlineKeyboardButton("🔄 Refresh", callback_data="check_subscription")])
            
            await message.reply(
                "**❗ You must join our channels to use this bot!**\n\n"
                "Please join all channels and click the Refresh button below.",
                disable_web_page_preview=True,
                reply_markup=InlineKeyboardMarkup(buttons)
            )
            return False
        else:
            return True
            
    except Exception as e:
        print(f"Force Subscribe Error: {e}")
        return True

# Callback query handler for subscription check
@app.on_callback_query(filters.regex("check_subscription"))
async def check_subscription(client, callback_query):
    user_id = callback_query.from_user.id
    message = callback_query.message
    
    subscription_status = await check_both_subscriptions(client, user_id)
    
    if subscription_status["channel1"] and subscription_status["channel2"]:
        await callback_query.answer("✅ Thank you for subscribing to all channels!", show_alert=True)
        await message.delete()
    else:
        channels_to_join = []
        
        if not subscription_status["channel1"] and FORCE_SUB_CHANNEL1:
            channel_info = await client.get_chat(FORCE_SUB_CHANNEL1)
            channels_to_join.append(channel_info.title)
            
        if not subscription_status["channel2"] and FORCE_SUB_CHANNEL2:
            channel_info = await client.get_chat(FORCE_SUB_CHANNEL2)
            channels_to_join.append(channel_info.title)
            
        channels_text = " and ".join(channels_to_join)
        await callback_query.answer(f"❌ You still need to join {channels_text}.", show_alert=True)









# Base prices for 1-month plans
REGULAR_MONTHLY_PRICE = 30  # ₹30 for regular plan
STUDENT_MONTHLY_PRICE = 10  # ₹10 for student plan

# Discount multipliers for longer durations (slightly discounted for longer commitments)
DURATION_MULTIPLIERS = {
    "1month": 1.0,         # No discount for 1 month
    "3months": 2.85,       # ~5% discount for 3 months (instead of 3.0x)
    "6months": 5.33,       # ~11% discount for 6 months (instead of 6.0x)
    "1year": 10.0          # ~16% discount for 1 year (instead of 12.0x)
}

# Duration display names
DURATION_NAMES = {
    "1month": "1 Month",
    "3months": "3 Months",
    "6months": "6 Months",
    "1year": "1 Year"
}

# Calculate price for a specific plan and duration
def calculate_price(base_price, duration):
    multiplier = DURATION_MULTIPLIERS.get(duration, 1.0)
    return int(base_price * multiplier)

# Handler for the /plans command
@app.on_message(filters.command("plans"))
async def plans_command(client, message):
    """Display available subscription plans"""
    
    # Create the initial plans menu
    plans_text = "**📑 Available Subscription Plans 📑**\n\n"
    plans_text += "Choose from our Regular or Student plans below:"
    
    # Create keyboard with two main options
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("💎 Regular", callback_data="show_regular_plans"),
            InlineKeyboardButton("🎓 Student", callback_data="show_student_plans")
        ],
        [InlineKeyboardButton("❌ Cancel", callback_data="cancel_plans")]
    ])
    
    await message.reply_text(plans_text, reply_markup=keyboard)

    


@app.on_message(filters.command("start"))
async def start_command(client, message):
    user_id = message.from_user.id
    username = message.from_user.username
    
    # Add user to database
    await db.add_user(user_id, username)
    if not await force_subscribe(client, message):
        return    
    
    # Welcome message
    await message.reply(
        f"👋 Hello {message.from_user.mention}!\n\n"
        f"I'm a YouTube-DL Bot that can download videos from various websites.\n\n"
        f"Just send me a valid URL and I'll handle the rest!\n\n"
        f"Use /help to see available commands.",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton("⚙️ Settings", callback_data="settings"),
                InlineKeyboardButton("❓ Help", callback_data="help_button")
            ],
            [
                InlineKeyboardButton("📢 Updates", callback_data="updates"),
                InlineKeyboardButton("🛠️ Support", callback_data="support")
            ],
            [InlineKeyboardButton("ℹ️ About", callback_data="about")]
        ])
    )

@app.on_message(filters.command("help"))
async def help_command(client, message):
    await message.reply(
        "**Available Commands:**\n\n"
        "/start - Start the bot\n"
        "/help - Show this message\n"
        "/settings - Configure bot settings\n"
       
        "/clearthumbnail - Remove custom thumbnail\n"
        "/caption - Set custom caption (Send with your caption text)\n"
        "/clearcaption - Remove custom caption\n"
        "/record <m3u8_url> <HH:MM:SS> <title> - Record M3U8 (Admins/Paid only)\n\n"
        "Just Send Thumbnail to save it\n\n"
        "**How to use:**\n"
        "Simply send a valid URL, and I'll fetch the available formats for you to download.",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("◀️ Back", callback_data="back_to_start")]
        ])
    )

@app.on_message(filters.command("settings"))
async def settings_command(client, message):
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await db.add_user(user_id, message.from_user.username)
        user_data = await db.get_user(user_id)
    
    # Check if user is banned
    if user_data.get("banned", False):
        await message.reply("You are banned from using this bot.")
        return
    
    # Get user settings
    upload_mode = user_data.get("upload_mode", DEFAULT_UPLOAD_MODE)
    split_enabled = user_data.get("split_enabled", DEFAULT_SPLIT_SETTING)
    caption_enabled = user_data.get("caption_enabled", False)
    generate_screenshots = user_data.get("generate_screenshots", False)
    generate_sample_video = user_data.get("generate_sample_video", False)
    
    # Create settings markup
    settings_markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"Upload as: {'Video' if upload_mode == 'video' else 'File'}", 
                callback_data="toggle_upload_mode"
            )
        ],
        [
            InlineKeyboardButton(
                f"Split files: {'Enabled' if split_enabled else 'Disabled'}", 
                callback_data="toggle_split"
            )
        ],
        [
            InlineKeyboardButton(
                f"Caption: {'Enabled' if caption_enabled else 'Disabled'}", 
                callback_data="toggle_caption"
            )
        ],
        [
            InlineKeyboardButton(
                f"Screenshots: {'Enabled' if generate_screenshots else 'Disabled'}", 
                callback_data="toggle_screenshots"
            )
        ],
        [
            InlineKeyboardButton(
                f"Sample Video: {'Enabled' if generate_sample_video else 'Disabled'}", 
                callback_data="toggle_sample_video"
            )
        ],
        [
            
            InlineKeyboardButton("Close", callback_data="close_settings")
        ]
    ])
    
    await message.reply(
        "**Bot Settings**\n\n"
        f"Upload Mode: {'Video' if upload_mode == 'video' else 'File'}\n"
        f"Split Files: {'Enabled' if split_enabled else 'Disabled'}\n"
        f"Custom Caption: {'Enabled' if caption_enabled else 'Disabled'}\n"
        f"Generate Screenshots: {'Enabled' if generate_screenshots else 'Disabled'}\n"
        f"Generate Sample Video: {'Enabled' if generate_sample_video else 'Disabled'}",
        reply_markup=settings_markup
    )

@app.on_message(filters.photo)
async def save_thumbnail(client, message):
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await db.add_user(user_id, message.from_user.username)
    
    # Get the photo file_id
    photo = message.photo.file_id
    
    # Save to database
    success = await db.set_thumbnail(user_id, photo)
    
    if success:
        await message.reply("✅ Thumbnail saved successfully!")
    else:
        await message.reply("❌ Failed to set thumbnail. Please try again.")





@app.on_message(filters.command("clearthumbnail"))
async def clear_thumbnail(client, message):
    user_id = message.from_user.id
    
    # Remove thumbnail from database
    success = await db.set_thumbnail(user_id, None)
    
    if success:
        await message.reply("✅ Custom thumbnail has been removed.")
    else:
        await message.reply("❌ Failed to remove thumbnail. Please try again.")

@app.on_message(filters.command("caption"))
async def set_caption(client, message):
    user_id = message.from_user.id
    
    # Check if there's caption text
    if len(message.command) < 2:
        await message.reply(
            "Please provide a caption text.\n\n"
            "Example: `/caption Your custom caption here`"
        )
        return
    
    # Get caption text
    caption = message.text.split(None, 1)[1]
    
    # Save to database
    success = await db.set_caption(user_id, caption)
    await db.update_user_settings(user_id, {"caption_enabled": True})
    
    if success:
        await message.reply(
            f"✅ Custom caption has been set successfully!\n\n"
            f"Your caption: {caption}"
        )
    else:
        await message.reply("❌ Failed to set caption. Please try again.")

@app.on_message(filters.command("clearcaption"))
async def clear_caption(client, message):
    user_id = message.from_user.id
    
    # Remove caption from database
    success = await db.delete_caption(user_id)
    
    if success:
        await message.reply("✅ Custom caption has been removed.")
    else:
        await message.reply("❌ Failed to remove caption. Please try again.")

# Admin commands
@app.on_message(filters.command("broadcast") & filters.user(ADMINS))
async def broadcast(client, message):
    if len(message.command) < 2:
        await message.reply("Please provide a message to broadcast.")
        return
    
    broadcast_message = message.text.split(None, 1)[1]
    users = await db.get_all_users()
    
    sent = 0
    failed = 0
    status_msg = await message.reply("Broadcasting message...")
    
    for user in users:
        try:
            await client.send_message(user["user_id"], broadcast_message)
            sent += 1
            # Update status every 20 messages
            if sent % 20 == 0:
                await status_msg.edit(f"Broadcasting message...\nSent: {sent}\nFailed: {failed}")
            await asyncio.sleep(0.1)  # Small delay to avoid flood
        except Exception as e:
            logger.error(f"Failed to broadcast to {user['user_id']}: {e}")
            failed += 1
    
    await status_msg.edit(f"✅ Broadcast completed!\nSent: {sent}\nFailed: {failed}")

@app.on_message(filters.command("ban") & filters.user(ADMINS))
async def ban_user(client, message):
    if len(message.command) < 2:
        await message.reply("Please provide a user ID to ban.")
        return
    
    try:
        user_id = int(message.command[1])
        success = await db.ban_user(user_id, True)
        
        if success:
            await message.reply(f"✅ User {user_id} has been banned.")
        else:
            await message.reply(f"❌ Failed to ban user {user_id}.")
    except ValueError:
        await message.reply("Please provide a valid user ID.")



# Helper function to format duration for display
def format_time_remaining(days):
    if days <= 0:
        return "Expired"
    elif days == 1:
        return "1 day"
    elif days < 30:
        return f"{days} days"
    elif days < 365:
        months = days // 30
        remaining_days = days % 30
        if months == 1:
            month_text = "1 month"
        else:
            month_text = f"{months} months"
            
        if remaining_days > 0:
            return f"{month_text} and {remaining_days} days"
        return month_text
    else:
        years = days // 365
        remaining_days = days % 365
        if years == 1:
            year_text = "1 year"
        else:
            year_text = f"{years} years"
            
        if remaining_days > 30:
            months = remaining_days // 30
            if months == 1:
                return f"{year_text} and 1 month"
            else:
                return f"{year_text} and {months} months"
        return year_text

# Notification function
async def notify_user_about_subscription(client, user_id, expiry_date, is_new=True):
    """
    Send notification to user about their subscription status
    
    Parameters:
    - client: Bot client instance
    - user_id: User ID to notify
    - expiry_date: When the subscription expires
    - is_new: Whether this is a new subscription or renewal
    """
    start_date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    end_date = expiry_date.strftime("%Y-%m-%d %H:%M:%S")
    
    # Calculate subscription duration for display
    days_remaining = (expiry_date - datetime.datetime.now()).days
    duration_text = format_time_remaining(days_remaining)
    
    action = "started" if is_new else "renewed"
    
    message = f"🎉 **Premium Subscription {action}!** 🎉\n\n"
    message += f"📅 **Started on:** {start_date}\n"
    message += f"📅 **Ending on:** {end_date}\n"
    message += f"⏱️ **Duration:** {duration_text}\n\n"
    message += "✨ Enjoy the bot and all premium features! ✨\n\n"
    message += "Use /upgrade command anytime to check your subscription status."
    
    try:
        await client.send_message(chat_id=user_id, text=message)
        logger.info(f"Subscription notification sent to user {user_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to send subscription notification to user {user_id}: {e}")
        return False

# Add paid user command
@app.on_message(filters.command("addpaid") & filters.user(ADMINS))
async def add_paid_user(client, message):
    if len(message.command) < 2:
        await message.reply("Please provide a user ID and optional expiry duration.\nFormat: /addpaid <user_id> [duration]\nExample: /addpaid 12456767 36d")
        return
    
    try:
        user_id = int(message.command[1])
        
        # Check if expiry duration is provided
        expiry_date = None
        if len(message.command) >= 3:
            duration_str = message.command[2]
            
            # Parse the duration (e.g., "36d", "2m", "1y")
            duration_match = re.match(r"(\d+)([dmy])", duration_str)
            if duration_match:
                amount = int(duration_match.group(1))
                unit = duration_match.group(2)
                
                now = datetime.datetime.now()
                
                if unit == "d":
                    expiry_date = now + datetime.timedelta(days=amount)
                elif unit == "m":
                    expiry_date = now + datetime.timedelta(days=amount * 30)  # Approximate months
                elif unit == "y":
                    expiry_date = now + datetime.timedelta(days=amount * 365)  # Approximate years
            
            if not expiry_date:
                await message.reply("Invalid duration format. Please use format like 30d (30 days), 2m (2 months), or 1y (1 year).")
                return
        
        # Check if user exists in database
        user_data = await db.get_user(user_id)
        if not user_data:
            await message.reply(f"⚠️ User {user_id} not found in database. Adding user...")
            await db.add_user(user_id)
        
        # Check if user was already a paid user (to determine if this is new subscription or renewal)
        is_new_subscription = not user_data or not user_data.get("is_paid", False)
        
        # Update the database with the paid status and expiry date
        success = await db.set_paid_status(user_id, True, expiry_date)
        
        if success:
            # Format expiry date for display
            expiry_msg = f" until {expiry_date.strftime('%Y-%m-%d %H:%M:%S')}" if expiry_date else ""
            duration_text = format_time_remaining((expiry_date - datetime.datetime.now()).days) if expiry_date else "indefinitely"
            
            await message.reply(f"✅ User {user_id} has been added as a paid user {expiry_msg}.\nSubscription duration: {duration_text}")
            
            # Notify the user about their subscription
            if expiry_date:
                notification_sent = await notify_user_about_subscription(client, user_id, expiry_date, is_new=is_new_subscription)
                if not notification_sent:
                    await message.reply(f"⚠️ Failed to send notification to user {user_id}. They might have blocked the bot.")
        else:
            await message.reply(f"❌ Failed to add user {user_id} as paid user.")
    except ValueError:
        await message.reply("Please provide a valid user ID.")

# Remove paid status command
@app.on_message(filters.command("removepaid") & filters.user(ADMINS))
async def remove_paid_user(client, message):
    if len(message.command) < 2:
        await message.reply("Please provide a user ID to remove paid status.\nFormat: /removepaid <user_id>")
        return
    
    try:
        user_id = int(message.command[1])
        
        # Get user data
        user_data = await db.get_user(user_id)
        if not user_data:
            await message.reply(f"❌ User {user_id} not found in database.")
            return
            
        if not user_data.get("is_paid", False):
            await message.reply(f"⚠️ User {user_id} is not a paid user.")
            return
        
        # Remove paid status
        success = await db.set_paid_status(user_id, False, None)
        
        if success:
            await message.reply(f"✅ Paid status removed from user {user_id}.")
            
            # Notify the user
            try:
                await client.send_message(
                    chat_id=user_id,
                    text="⚠️ **Your premium subscription has been cancelled.**\n\nYou no longer have access to premium features.\nContact an admin if you believe this is a mistake."
                )
            except Exception as e:
                await message.reply(f"⚠️ Failed to send notification to user {user_id}: {e}")
        else:
            await message.reply(f"❌ Failed to remove paid status from user {user_id}.")
    except ValueError:
        await message.reply("Please provide a valid user ID.")

# Command to check subscription status
@app.on_message(filters.command("upgrade"))
async def check_subscription_status(client, message):
    """Command to let users check their subscription status"""
    user_id = message.from_user.id
    
    # Get user data and ensure expiry is checked
    user_data = await db.get_user(user_id)
    
    if not user_data:
        # User not in database, add them
        await db.add_user(user_id, message.from_user.username)
        user_data = await db.get_user(user_id)
    
    if user_data.get("is_paid", False):
        # User has an active subscription
        if "paid_expiry" in user_data and user_data["paid_expiry"]:
            days_left = (user_data["paid_expiry"] - datetime.datetime.now()).days
            expiry_date = user_data["paid_expiry"].strftime("%Y-%m-%d %H:%M:%S")
            start_date = user_data.get("subscription_start", datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
            duration_text = format_time_remaining(days_left)
            
            response = f"✅ **You have an active premium subscription!**\n\n"
            response += f"📅 **Started on:** {start_date}\n"
            response += f"📅 **Expires on:** {expiry_date}\n"
            response += f"⏱️ **Time remaining:** {duration_text}\n\n"
            
            if days_left < 7:
                response += "⚠️ Your subscription is ending soon. Contact an admin to renew."
            else:
                response += "Enjoy using all premium features of the bot!"
        else:
            response = "✅ **You have an active premium subscription without expiration!**\n\n"
            response += "Enjoy using all premium features of the bot!"
    else:
        # User doesn't have an active subscription
        response = "❌ **You don't have an active premium subscription.**\n\n"
        response += "Get premium to access exclusive features:\n"
        response += "• Upload larger files\n"
        response += "• Higher processing speed\n"
        response += "• Custom thumbnail support\n"
        response += "• Priority support\n\n"
        response += "Contact an admin to purchase a subscription."
    
    await message.reply(response)

# Command to list all paid users (for admins)
@app.on_message(filters.command("paidusers") & filters.user(ADMINS))
async def list_paid_users(client, message):
    """List all users with active paid subscriptions"""
    # Get current paid users (this automatically checks and updates expired subscriptions)
    paid_users = await db.get_paid_users()
    
    if not paid_users:
        await message.reply("No active paid users found.")
        return
    
    now = datetime.datetime.now()
    response = f"📊 **Active Paid Users: {len(paid_users)}**\n\n"
    
    for i, user in enumerate(paid_users, 1):
        user_id = user["user_id"]
        username = user.get("username", "")
        username_text = f" (@{username})" if username else ""
        
        if "paid_expiry" in user and user["paid_expiry"]:
            days_left = (user["paid_expiry"] - now).days
            expiry_date = user["paid_expiry"].strftime("%Y-%m-%d")
            response += f"{i}. User ID: `{user_id}`{username_text}\n   Expires: {expiry_date} ({days_left} days left)\n\n"
        else:
            response += f"{i}. User ID: `{user_id}`{username_text}\n   No expiration date\n\n"
    
    await message.reply(response)



@app.on_message(filters.command("unban") & filters.user(ADMINS))
async def unban_user(client, message):
    if len(message.command) < 2:
        await message.reply("Please provide a user ID to unban.")
        return
    
    try:
        user_id = int(message.command[1])
        success = await db.ban_user(user_id, False)
        
        if success:
            await message.reply(f"✅ User {user_id} has been unbanned.")
        else:
            await message.reply(f"❌ Failed to unban user {user_id}.")
    except ValueError:
        await message.reply("Please provide a valid user ID.")
        

@app.on_message(filters.regex(yt_helper.URL_PATTERN) & filters.private)
async def url_handler(client, message):
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    # Check if user exists and is not banned
    if not user_data:
        await db.add_user(user_id, message.from_user.username)
        user_data = await db.get_user(user_id)
    
    if user_data.get("banned", False):
        await message.reply("You are banned from using this bot.")
        return
    
    # Check if user is paid
    is_paid = user_data.get("is_paid", False) or user_id in PAID_USERS
    
    # If user is not paid and not admin, check daily limit
    if not is_paid and user_id not in ADMINS:
        # Get current task count
        task_count = await db.get_daily_task_count(user_id)
        
        # Check if user has reached daily limit 
        if task_count >= TASKS:
            await message.reply(
                f"⚠️ You have reached your daily limit of {TASKS} downloads.\n\n"
                "Please try again tomorrow or upgrade to a paid plan \\plans for unlimited downloads.\n\n"
                f"Contact: {CONTACT_ADMIN}\n\nor Contact @Shitijbro"
            )
            return
    
    # Check if URL is valid
    url = message.text.strip()
    if not yt_helper.is_valid_url(url):
        await message.reply("❌ Invalid URL. Please send a valid YTDL-supported URL.")
        return
    
    # Check if there's already an active download for this user
    if user_id in active_downloads:
        await message.reply("⚠️ You already have an active download. Please wait for it to complete.")
        return
    
    # Create a unique ID for this URL
    url_id = str(uuid.uuid4())
    
    # Store URL in database
    await db.store_url(url_id, url, user_id)
    
    # If user is not paid and not admin, increment their daily task count
    if not is_paid and user_id not in ADMINS:
        task_count = await db.track_daily_task(user_id)
        tasks_remaining = TASKS - task_count
        
        # Send processing message with task limit info
        processing_msg = await message.reply(
            f"🔍 Processing URL... Please wait.\n\n"
            f"📊 You have used {task_count}/{TASKS} downloads today. {tasks_remaining} remaining."
        )
    else:
        # For paid users or admins, just send normal processing message
        processing_msg = await message.reply("🔍 Processing URL... Please wait.")
    
    try:
        # Get video info
        video_info = await yt_helper.get_video_info(url)
        
        if not video_info:
            await processing_msg.edit("❌ Failed to fetch video information. Make sure the URL is valid and supported.")
            return
        
        # Prepare format buttons
        format_buttons = []
        for fmt in video_info['formats']:
            if fmt.get('format_id') and fmt.get('resolution'):
                size_info = f" | {fmt['size_str']}" if fmt.get('size_str') else ""
                btn_text = f"{fmt['resolution']} ({fmt['ext']}){size_info}"
                callback_data = f"dl|{url_id}|{fmt['format_id']}"
                format_buttons.append([InlineKeyboardButton(btn_text, callback_data=callback_data)])
        
        # Add cancel button
        format_buttons.append([InlineKeyboardButton("Cancel", callback_data=f"cancel|{url_id}")])
        
        # Create markup
        format_markup = InlineKeyboardMarkup(format_buttons)
        
        # Update message with video info and format selection
        if not is_paid and user_id not in ADMINS:
            task_count = await db.get_daily_task_count(user_id)
            tasks_remaining = TASKS - task_count
            
            await processing_msg.edit(
                f"📹 **{video_info['title']}**\n\n"
                f"👤 **Uploader:** {video_info['uploader']}\n"
                f"⏱️ **Duration:** {format_duration(video_info['duration'])}\n\n"
                f"📊 You have used {task_count}/{TASKS} downloads today. {tasks_remaining} remaining.\n\n"
                f"Please select a format to download:",
                reply_markup=format_markup
            )
        else:
            await processing_msg.edit(
                f"📹 **{video_info['title']}**\n\n"
                f"👤 **Uploader:** {video_info['uploader']}\n"
                f"⏱️ **Duration:** {format_duration(video_info['duration'])}\n\n"
                f"Please select a format to download:",
                reply_markup=format_markup
            )
    except Exception as e:
        logger.error(f"Error processing URL: {e}")
        await processing_msg.edit(f"❌ An error occurred: {str(e)}")




# ---------------------------------------------------------------------------
# /record <m3u8_url> <HH:MM:SS> <title>
# Admins and active paid users only.
# ---------------------------------------------------------------------------

def parse_record_duration(value):
    """Parse HH:MM:SS, MM:SS, or seconds into a positive duration."""
    value = value.strip()
    if value.isdigit():
        seconds = int(value)
    else:
        parts = value.split(":")
        if len(parts) not in (2, 3) or not all(part.isdigit() for part in parts):
            raise ValueError("Use HH:MM:SS, MM:SS, or seconds.")
        nums = [int(part) for part in parts]
        if len(nums) == 3:
            hours, minutes, secs = nums
            if minutes > 59 or secs > 59:
                raise ValueError("Invalid time. Use HH:MM:SS.")
            seconds = hours * 3600 + minutes * 60 + secs
        else:
            minutes, secs = nums
            if secs > 59:
                raise ValueError("Invalid time. Use MM:SS.")
            seconds = minutes * 60 + secs

    if seconds <= 0:
        raise ValueError("Recording duration must be greater than zero.")
    if seconds > 6 * 60 * 60:
        raise ValueError("Maximum recording duration is 06:00:00.")
    return seconds


def safe_record_title(title):
    """Make a user-supplied title safe for a filename and Telegram caption."""
    title = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", title).strip(" ._-")
    title = re.sub(r"\s+", " ", title)
    return (title[:100] or "M3U8 Recording")


def get_ffmpeg_cookie_header(stream_url):
    """Read Netscape cookie jars beside main.py and build a host-matched header."""
    from urllib.parse import urlparse

    host = (urlparse(stream_url).hostname or "").lower()
    if not host:
        return None

    base_dir = os.path.dirname(os.path.abspath(__file__))
    cookie_names = (
        "cookies.txt", "youtube.cookies.txt", "Vimeo.cookies.txt",
        "Dailymotion.cookies.txt", "bilibili.cookies.txt"
    )
    cookie_paths = [os.path.join(base_dir, name) for name in cookie_names]
    cookie_paths += [os.path.join(base_dir, "cookies", name) for name in cookie_names]

    pairs = {}
    for cookie_path in cookie_paths:
        if not os.path.isfile(cookie_path):
            continue
        try:
            with open(cookie_path, "r", encoding="utf-8", errors="ignore") as cookie_file:
                for raw_line in cookie_file:
                    line = raw_line.strip()
                    if not line or line.startswith("#") and not line.startswith("#HttpOnly_"):
                        continue
                    if line.startswith("#HttpOnly_"):
                        line = line[len("#HttpOnly_"):]
                    fields = line.split("\t")
                    if len(fields) < 7:
                        continue
                    domain, _include_subdomains, _path, _secure, _expiry, name, value = fields[:7]
                    domain = domain.lstrip(".").lower()
                    if host == domain or host.endswith("." + domain):
                        if name and value:
                            pairs[name] = value
        except OSError:
            logger.warning("Could not read cookie file: %s", cookie_path)

    if not pairs:
        return None
    # FFmpeg's HTTP cookies option accepts Set-Cookie-style cookie strings.
    return "; ".join(f"{name}={value}" for name, value in pairs.items()) + ";"


@app.on_message(filters.command("record") & filters.private)
async def record_m3u8_command(client, message):
    user_id = message.from_user.id

    # Admins always have access. Other users need an active paid subscription.
    try:
        user_data = await db.get_user(user_id)
        if not user_data:
            await db.add_user(user_id, message.from_user.username)
            user_data = await db.get_user(user_id) or {}
    except Exception:
        logger.exception("Could not read user access data for /record")
        await message.reply_text("❌ Could not verify your account. Please try again.")
        return

    is_admin = user_id in ADMINS
    is_paid = bool(user_data.get("is_paid", False)) or user_id in PAID_USERS
    expiry = user_data.get("paid_expiry")
    if is_paid and expiry:
        try:
            if isinstance(expiry, str):
                expiry = datetime.datetime.fromisoformat(expiry.replace("Z", "+00:00"))
            now = datetime.datetime.now(expiry.tzinfo if getattr(expiry, "tzinfo", None) else None)
            if expiry <= now:
                is_paid = False
        except (TypeError, ValueError):
            logger.warning("Could not parse paid expiry for user %s: %r", user_id, expiry)
            is_paid = False

    if not (is_admin or is_paid):
        await message.reply_text(
            "⛔ **Access Denied!**\n\n"
            "The /record command is available only to Admins and active Paid Users."
        )
        return

    # Keep the full remaining text as the recording title.
    command_text = message.text or ""
    parts = command_text.split(None, 3)
    if len(parts) < 4:
        await message.reply_text(
            "**Usage:**\n`/record <m3u8_url> <HH:MM:SS> <title>`\n\n"
            "**Example:**\n`/record https://example.com/live/index.m3u8 00:10:00 My Recording Title`"
        )
        return

    stream_url = parts[1].strip()
    duration_text = parts[2].strip()
    title = safe_record_title(parts[3])
    try:
        record_seconds = parse_record_duration(duration_text)
    except ValueError as exc:
        await message.reply_text(f"❌ {exc}")
        return

    if not re.match(r"^https?://", stream_url, re.IGNORECASE):
        await message.reply_text("❌ Please provide a valid HTTP/HTTPS M3U8 URL.")
        return

    record_key = f"record:{user_id}"
    if record_key in active_downloads or user_id in active_downloads:
        await message.reply_text("⚠️ You already have an active download/recording. Please wait.")
        return

    output_dir = os.path.join(DOWNLOAD_PATH, "recordings")
    os.makedirs(output_dir, exist_ok=True)
    record_id = uuid.uuid4().hex[:8]
    output_path = os.path.join(output_dir, f"{title}_{user_id}_{record_id}.mp4")

    cookie_header = get_ffmpeg_cookie_header(stream_url)
    status = await message.reply_text(
        "🔴 **Recording started**\n\n"
        f"🎬 Title: `{title}`\n"
        f"⏱️ Duration: `{duration_text}`\n"
        f"🍪 Cookie file: {'Found' if cookie_header else 'Not found / not needed'}\n\n"
        "Please wait while FFmpeg records the stream..."
    )

    cancel_event = asyncio.Event()
    active_downloads[record_key] = cancel_event
    process = None
    try:
        def run_ffmpeg_recording():
            command = [
                "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "warning",
                "-reconnect", "1", "-reconnect_streamed", "1",
                "-reconnect_delay_max", "5", "-rw_timeout", "20000000",
            ]
            if cookie_header:
                command += ["-cookies", cookie_header]
            command += [
                "-i", stream_url, "-t", str(record_seconds),
                "-map", "0:v?", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                "-max_muxing_queue_size", "1024", "-movflags", "+faststart",
                output_path,
            ]
            proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            started = time.monotonic()
            while proc.poll() is None:
                if cancel_event.is_set():
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    raise InterruptedError("Recording cancelled by user.")
                if time.monotonic() - started > record_seconds + 300:
                    proc.kill()
                    raise subprocess.TimeoutExpired(command, record_seconds + 300)
                time.sleep(1)
            stderr = proc.stderr.read() if proc.stderr else ""
            if proc.returncode != 0:
                raise subprocess.CalledProcessError(proc.returncode, command, stderr=stderr)
            return True

        await asyncio.to_thread(run_ffmpeg_recording)

        if cancel_event.is_set():
            await status.edit_text("⏹️ Recording cancelled.")
            return
        if not os.path.isfile(output_path) or os.path.getsize(output_path) < 1024:
            await status.edit_text(
                "❌ **Recording failed.**\n\nThe stream returned no usable media. "
                "It may be offline, protected, or require different request headers/cookies."
            )
            return

        file_size = os.path.getsize(output_path)
        await status.edit_text(
            "✅ **Recording complete!**\n\n"
            f"🎬 Title: `{title}`\n"
            f"📦 Size: `{format_size(file_size)}`\n"
            "📤 Uploading to your chat and dump channel..."
        )

        metadata = await extract_video_metadata(output_path)
        caption = (
            f"🎬 **{title}**\n"
            f"⏱️ Requested duration: {duration_text}\n"
            f"👤 Recorded by: {message.from_user.mention}\n"
            "\nPowered by @ShitijRips"
        )
        await upload_file_with_progress(
            client=client, message=status, file_path=output_path,
            chat_id=user_id, caption=caption, upload_mode="video",
            thumb=None, duration=metadata.get("duration") or record_seconds,
            width=metadata.get("width"), height=metadata.get("height")
        )
        await status.edit_text(
            "✅ **Recording uploaded to your Telegram chat!**\n\n"
            f"🎬 Title: `{title}`\n"
            f"📦 Size: `{format_size(file_size)}`\n"
            "📁 Dump-channel backup upload was attempted; check bot logs if it is missing."
        )

    except InterruptedError:
        await status.edit_text("⏹️ Recording cancelled.")
    except subprocess.TimeoutExpired:
        logger.error("FFmpeg recording timed out for user %s", user_id)
        await status.edit_text("❌ Recording timed out. Check the stream or try a shorter duration.")
    except subprocess.CalledProcessError as exc:
        error_text = (exc.stderr or str(exc))[-1800:]
        logger.error("M3U8 recording failed for user %s: %s", user_id, error_text)
        await status.edit_text(
            "❌ **Recording failed.**\n\n"
            "FFmpeg could not read/convert this stream. Check that the M3U8 URL is live and "
            "that its cookie file is a valid Netscape cookies.txt file.\n\n"
            f"**FFmpeg:** `{error_text[-700:]}`"
        )
    except FileNotFoundError:
        logger.exception("FFmpeg executable not found")
        await status.edit_text("❌ FFmpeg is not installed or is not available in PATH.")
    except Exception as exc:
        logger.exception("Unexpected /record error")
        try:
            await status.edit_text(f"❌ Recording/upload error: {str(exc)[:800]}")
        except Exception:
            pass
    finally:
        active_downloads.pop(record_key, None)
        try:
            if os.path.exists(output_path):
                os.remove(output_path)
        except OSError as cleanup_error:
            logger.warning("Could not remove recording file: %s", cleanup_error)


# Callback query handler
@app.on_callback_query()
async def callback_handler(client, callback_query):
    user_id = callback_query.from_user.id
    data = callback_query.data
    message = callback_query.message
    
    # Get user data
    user_data = await db.get_user(user_id)
    if not user_data:
        await callback_query.answer("User not found in database.")
        return
    
    # Check if user is banned
    if user_data.get("banned", False):
        await callback_query.answer("You are banned from using this bot.")
        return
    
    # Handle settings callbacks
    if data == "settings":
        await callback_query.answer("Opening settings...")
        upload_mode = user_data.get("upload_mode", DEFAULT_UPLOAD_MODE)
        split_enabled = user_data.get("split_enabled", DEFAULT_SPLIT_SETTING)
        caption_enabled = user_data.get("caption_enabled", False)
        generate_screenshots = user_data.get("generate_screenshots", False)
        generate_sample_video = user_data.get("generate_sample_video", False)
    
        # Create settings markup
        settings_markup = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    f"Upload as: {'Video' if upload_mode == 'video' else 'File'}", 
                    callback_data="toggle_upload_mode"
                )
            ],
            [
                InlineKeyboardButton(
                    f"Split files: {'Enabled' if split_enabled else 'Disabled'}", 
                    callback_data="toggle_split"
                )
            ],
            [
                InlineKeyboardButton(
                    f"Caption: {'Enabled' if caption_enabled else 'Disabled'}", 
                    callback_data="toggle_caption"
                )
            ],
            [
                InlineKeyboardButton(
                    f"Screenshots: {'Enabled' if generate_screenshots else 'Disabled'}", 
                    callback_data="toggle_screenshots"
                )
            ],
            [
                InlineKeyboardButton(
                    f"Sample Video: {'Enabled' if generate_sample_video else 'Disabled'}", 
                    callback_data="toggle_sample_video"
                )
            ],
            [
                InlineKeyboardButton("◀️ Back", callback_data="back_to_start"),
                InlineKeyboardButton("Close", callback_data="close_settings")
            ]
        ])
    
        await message.edit(
            "**Bot Settings**\n\n"
            f"Upload Mode: {'Video' if upload_mode == 'video' else 'File'}\n"
            f"Split Files: {'Enabled' if split_enabled else 'Disabled'}\n"
            f"Custom Caption: {'Enabled' if caption_enabled else 'Disabled'}\n"
            f"Generate Screenshots: {'Enabled' if generate_screenshots else 'Disabled'}\n"
            f"Generate Sample Video: {'Enabled' if generate_sample_video else 'Disabled'}",
            reply_markup=settings_markup
        )                
        return
    
    elif data == "toggle_upload_mode":
        current_mode = user_data.get("upload_mode", DEFAULT_UPLOAD_MODE)
        new_mode = "file" if current_mode == "video" else "video"
        await db.update_user_settings(user_id, {"upload_mode": new_mode})
        
        await callback_query.answer(f"Upload mode changed to: {new_mode}")
        
        # Update settings message
        await update_settings_message(client, message, user_id)
        return
    
    elif data == "toggle_split":
        current_setting = user_data.get("split_enabled", DEFAULT_SPLIT_SETTING)
        await db.update_user_settings(user_id, {"split_enabled": not current_setting})
        
        await callback_query.answer(f"Split setting: {'Disabled' if current_setting else 'Enabled'}")
        
        # Update settings message
        await update_settings_message(client, message, user_id)
        return
    
    elif data == "toggle_caption":
        current_setting = user_data.get("caption_enabled", False)
        await db.update_user_settings(user_id, {"caption_enabled": not current_setting})
        
        if not current_setting and not user_data.get("caption"):
            await callback_query.answer("Caption enabled. Use /caption to set your caption.")
        else:
            await callback_query.answer(f"Caption: {'Disabled' if current_setting else 'Enabled'}")
        
        # Update settings message
        await update_settings_message(client, message, user_id)
        return
    
    elif data == "toggle_screenshots":
        current_setting = user_data.get("generate_screenshots", False)
        await db.update_user_settings(user_id, {"generate_screenshots": not current_setting})
        
        await callback_query.answer(f"Screenshots: {'Disabled' if current_setting else 'Enabled'}")
        
        # Update settings message
        await update_settings_message(client, message, user_id)
        return
    
    elif data == "toggle_sample_video":
        current_setting = user_data.get("generate_sample_video", False)
        await db.update_user_settings(user_id, {"generate_sample_video": not current_setting})
        
        await callback_query.answer(f"Sample video: {'Disabled' if current_setting else 'Enabled'}")
        
        # Update settings message
        await update_settings_message(client, message, user_id)
        return


    # Handle help button
    elif data == "help_button":
        await callback_query.answer("Opening help...")
        await message.edit(
            "**Available Commands:**\n\n"
            "/start - Start the bot\n"
            "/help - Show this message\n"
            "/settings - Configure bot settings\n"
            
            "/clearthumbnail - Remove custom thumbnail\n"
            "/caption - Set custom caption (Send with your caption text)\n"
            "/clearcaption - Remove custom caption\n"
            "/record <m3u8_url> <HH:MM:SS> <title> - Record M3U8 (Admins/Paid only)\n\n"
            "Just Send Thumbnail to save thumbnail"
            "**How to use:**\n"
            "Simply send a valid URL, and I'll fetch the available formats for you to download.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Back", callback_data="back_to_start")]
            ])
        )        
        
        return

    # Handle back to start
    elif data == "back_to_start":
        await callback_query.answer("Returning to start menu...")
        await message.edit(
            f"👋 Hello {callback_query.from_user.mention}!\n\n"
            f"I'm a YouTube-DL Bot that can download videos from various websites.\n\n"
            f"Just send me a valid URL and I'll handle the rest!\n\n"
            f"Use /help to see available commands.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("⚙️ Settings", callback_data="settings"),
                    InlineKeyboardButton("❓ Help", callback_data="help_button")
                ],
                [
                    InlineKeyboardButton("📢 Updates", callback_data="updates"),
                    InlineKeyboardButton("🛠️ Support", callback_data="support")
                ],
                [InlineKeyboardButton("ℹ️ About", callback_data="about")]
            ])
        )
        return

    # Handle updates button
    elif data == "updates":
        await callback_query.answer("Opening updates channel...")
        await message.edit(
            "📢 **Stay Updated**\n\n"
            "Join our updates channel to get the latest news and features about the bot:\n\n"
            "🔗 @Shitijbrobots",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("Join Channel", url="https://t.me/Shitijbrobots")],
                [InlineKeyboardButton("◀️ Back", callback_data="back_to_start")]
            ])
        )
        return

    # Handle support button
    elif data == "support":
        await callback_query.answer("Opening support...")
        await message.edit(
            "🛠️ **Get Support**\n\n"
            "If you need help or want to report an issue, join our support group:\n\n"
            "🔗 @Shitijbrobots",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("Support Group", url="https://t.me/Shitijbrobots")],
                [InlineKeyboardButton("◀️ Back", callback_data="back_to_start")]
            ])
        )
        return

    # Handle about button
    elif data == "about":
        await callback_query.answer("Opening about...")
        await message.edit(
            "ℹ️ **About This Bot**\n\n"
            "YouTube-DL Bot allows you to download videos from various websites in different formats.\n\n"
            "**Version:** 1.0.0\n"
            "**Developer:** @Shitijbro\n"
            "**Library:** Pyrogram\n"
            "**Downloader:** yt-dlp",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Back", callback_data="back_to_start")]
            ])
        )
        return
    elif data == "show_regular_plans":
        # Regular plans details - calculate prices based on the 1-month price
        text = "**💎 Regular Subscription Plans 💎**\n\n"
        text += "All plans include:\n"
        text += "• Split feature support\n"
        text += "• Custom thumbnail support\n"
        text += "• Custom caption support\n"
        text += "• Screenshots support\n"
        text += "• Sample video support\n\n"
        text += "Select a plan duration:"
        
        keyboard = []
        for duration in DURATION_MULTIPLIERS:
            price = calculate_price(REGULAR_MONTHLY_PRICE, duration)
            duration_name = DURATION_NAMES[duration]
            keyboard.append([
                InlineKeyboardButton(f"{duration_name} - ₹{price}", callback_data=f"regular_{duration}")
            ])
        
        keyboard.append([
            InlineKeyboardButton("◀️ Back", callback_data="back_to_main"), 
            InlineKeyboardButton("❌ Cancel", callback_data="cancel_plans")
        ])
        
        await callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        return
    elif data == "show_student_plans":
        # Student plans details - calculate prices based on the 1-month price
        text = "**🎓 Student Subscription Plans 🎓**\n\n"
        text += "Needs Students Proof to purchase\n\nAll plans include:\n"
        text += "• Split feature support\n"
        text += "• Custom thumbnail support\n"
        text += "• Custom caption support\n"
        text += "• Screenshots support\n"
        text += "• Sample video support\n\n"
        text += "Select a plan duration:"
        
        keyboard = []
        for duration in DURATION_MULTIPLIERS:
            price = calculate_price(STUDENT_MONTHLY_PRICE, duration)
            duration_name = DURATION_NAMES[duration]
            keyboard.append([
                InlineKeyboardButton(f"{duration_name} - ₹{price}", callback_data=f"student_{duration}")
            ])
        
        keyboard.append([
            InlineKeyboardButton("◀️ Back", callback_data="back_to_main"), 
            InlineKeyboardButton("❌ Cancel", callback_data="cancel_plans")
        ])
        
        await callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        return
    elif data == "back_to_main":
        # Return to main plans menu
        text = "**📑 Available Subscription Plans 📑**\n\n"
        text += "Choose from our Regular or Student plans below:"
        
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("💎 Regular", callback_data="show_regular_plans"),
                InlineKeyboardButton("🎓 Student", callback_data="show_student_plans")
            ],
            [InlineKeyboardButton("❌ Cancel", callback_data="cancel_plans")]
        ])
        
        await callback_query.edit_message_text(text, reply_markup=keyboard)
        return
    elif data.startswith(("regular_", "student_")):
        # Show plan details
        plan_parts = data.split("_")
        plan_type = plan_parts[0]  # "regular" or "student"
        duration = plan_parts[1]   # "1month", "3months", etc.
        
        # Get the base price based on plan type
        base_price = REGULAR_MONTHLY_PRICE if plan_type == "regular" else STUDENT_MONTHLY_PRICE
        price = calculate_price(base_price, duration)
        duration_name = DURATION_NAMES[duration]
        
        # Create plan details text
        emoji = "💎" if plan_type == "regular" else "🎓"
        plan_title = "Regular" if plan_type == "regular" else "Student"
        
        text = f"**{emoji} {plan_title} Plan - {duration_name} Subscription {emoji}**\n\n"
        text += f"**Price:** ₹{price}\n"
        text += f"**Duration:** {duration_name}\n\n"
        text += "**Features:**\n"
        text += "• Split feature support\n"
        text += "• Custom thumbnail support\n"
        text += "• Custom caption support\n"
        text += "• Screenshots support\n"
        text += "• Sample video support\n\n"
        
        if plan_type == "student":
            text += "**Note:** Student verification required\n\n"
            
        text += "To purchase this plan, please contact @Shitijbro"
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("💰 Purchase", callback_data=f"purchase_{plan_type}_{duration}")],
            [
                InlineKeyboardButton("◀️ Back", callback_data=f"show_{plan_type}_plans"), 
                InlineKeyboardButton("❌ Cancel", callback_data="cancel_plans")
            ]
        ])
        
        await callback_query.edit_message_text(text, reply_markup=keyboard)
        return
    # Purchase handlers
    elif data.startswith("purchase_"):
        # Handle purchase callbacks
        plan_parts = data.split("_")
        plan_type = plan_parts[1]  # "regular" or "student"
        duration = plan_parts[2]   # "1month", "3months", etc.
        
        duration_name = DURATION_NAMES[duration]
        plan_title = "Regular" if plan_type == "regular" else "Student"
        
        text = f"To complete your purchase of the {plan_title} {duration_name} plan, please contact @Shitijbro.\n\n"
        text += "They will assist you with payment and activation."
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("◀️ Back to Plans", callback_data="back_to_main")],
            [InlineKeyboardButton("❌ Close", callback_data="cancel_plans")]
        ])
        
        await callback_query.edit_message_text(text, reply_markup=keyboard)
        return
        
    elif data == "cancel_plans":
        # Cancel and delete the message
        await callback_query.message.delete()
        await callback_query.answer("Plans Canceled")
    # Always answer the callback query to remove the loading indicator
    #        

    elif data == "close_settings":
        await callback_query.message.delete()
        await callback_query.answer("Settings closed")
        return
    
    # Handle download callbacks
    if data.startswith("dl|"):
        parts = data.split("|")
        if len(parts) != 3:
            await callback_query.answer("Invalid callback data")
            return
        
        _, url_id, format_id = parts
        url_data = await db.get_url(url_id)
        
        if not url_data:
            await callback_query.answer("URL not found in database")
            return
        
        # Get the URL
        url = url_data.get("url")
        
        # Answer the callback query
        await callback_query.answer("Starting download...")
        
        # Update message
        await message.edit(
            f"⏬ **Downloading...**\n\n"
         #   f"Format: {format_id}\n\n"
            f"Please wait, this might take some time.",

        )
        
        # Create a lock for this download
       # if user_id not in download_locks:
          #  download_locks[user_id] = asyncio.Lock()
        
        # Create a cancel event
        cancel_event = asyncio.Event()
        active_downloads[url_id] = cancel_event
        
        # Start download process in background
        asyncio.create_task(process_download(client, message, url, url_id, format_id, user_id, cancel_event))
        return
    
    # Handle cancellation
    if data.startswith("cancel|"):
        url_id = data.split("|")[1]
        await message.edit("❌ Operation cancelled.")
        await callback_query.answer("Operation cancelled")
        return
    
    if data.startswith("cancel_dl|"):
        url_id = data.split("|")[1]
        
        if url_id in active_downloads:
            active_downloads[url_id].set()
            await callback_query.answer("Download cancellation requested. Please wait...")
            
            # Update message
            await message.edit(
                "⏹️ **Download Cancelled**\n\n"
                "The download has been cancelled by user."
            )
        else:
            await callback_query.answer("No active download to cancel")
        return
    
    # Handle progress button click
    if data == "progress":
        await callback_query.answer("Download in progress...")
        return

# Helper function to update settings message
async def update_settings_message(client, message, user_id):
    user_data = await db.get_user(user_id)
    if not user_data:
        return
    
    # Get user settings
    upload_mode = user_data.get("upload_mode", DEFAULT_UPLOAD_MODE)
    split_enabled = user_data.get("split_enabled", DEFAULT_SPLIT_SETTING)
    caption_enabled = user_data.get("caption_enabled", False)
    generate_screenshots = user_data.get("generate_screenshots", False)
    generate_sample_video = user_data.get("generate_sample_video", False)
    
    # Create settings markup
    settings_markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"Upload as: {'Video' if upload_mode == 'video' else 'File'}", 
                callback_data="toggle_upload_mode"
            )
        ],
        [
            InlineKeyboardButton(
                f"Split files: {'Enabled' if split_enabled else 'Disabled'}", 
                callback_data="toggle_split"
            )
        ],
        [
            InlineKeyboardButton(
                f"Caption: {'Enabled' if caption_enabled else 'Disabled'}", 
                callback_data="toggle_caption"
            )
        ],
        [
            InlineKeyboardButton(
                f"Screenshots: {'Enabled' if generate_screenshots else 'Disabled'}", 
                callback_data="toggle_screenshots"
            )
        ],
        [
            InlineKeyboardButton(
                f"Sample Video: {'Enabled' if generate_sample_video else 'Disabled'}", 
                callback_data="toggle_sample_video"
            )
        ],
        [
            InlineKeyboardButton("◀️ Back", callback_data="back_to_start"),
            InlineKeyboardButton("Close", callback_data="close_settings")
        ]
    ])
    
    try:
        await message.edit(
            "**Bot Settings**\n\n"
            f"Upload Mode: {'Video' if upload_mode == 'video' else 'File'}\n"
            f"Split Files: {'Enabled' if split_enabled else 'Disabled'}\n"
            f"Custom Caption: {'Enabled' if caption_enabled else 'Disabled'}\n"
            f"Generate Screenshots: {'Enabled' if generate_screenshots else 'Disabled'}\n"
            f"Generate Sample Video: {'Enabled' if generate_sample_video else 'Disabled'}",
            reply_markup=settings_markup
        )
    except MessageNotModified:
        pass  # Message content is the same

# Helper function to format duration
def format_duration(seconds):
    if not seconds:
        return "Unknown"
    
    seconds = int(seconds)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    seconds = seconds % 60
    
    if hours > 0:
        return f"{hours}h {minutes}m {seconds}s"
    else:
        return f"{minutes}m {seconds}s"


            



def format_size(size_in_bytes):
    """Format size in bytes to human readable format"""
    if size_in_bytes < 1024:
        return f"{size_in_bytes} B"
    elif size_in_bytes < 1024 * 1024:
        return f"{size_in_bytes / 1024:.2f} KB"
    elif size_in_bytes < 1024 * 1024 * 1024:
        return f"{size_in_bytes / (1024 * 1024):.2f} MB"
    else:
        return f"{size_in_bytes / (1024 * 1024 * 1024):.2f} GB"

def format_time(seconds):
    """Format seconds to HH:MM:SS"""
    if not seconds:
        return "00:00"
    
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    else:
        return f"{minutes:02d}:{seconds:02d}"

async def extract_video_metadata(file_path):
    """Extract video metadata using Hachoir"""
    width = height = None
    duration = 0
    
    try:
        parser = createParser(file_path)
        if parser:
            metadata = extractMetadata(parser)
            if metadata:
                if metadata.has("width"):
                    width = metadata.get("width")
                if metadata.has("height"):
                    height = metadata.get("height")
                if metadata.has("duration"):
                    duration = metadata.get("duration").seconds
            parser.close()
    except Exception as e:
        logger.error(f"Error extracting video metadata: {e}")
    
    return {
        "width": width,
        "height": height,
        "duration": duration
    }

async def upload_file_with_progress(client, message, file_path, chat_id, caption, upload_mode, thumb=None, duration=None, width=None, height=None):
    """Upload file with progress updates"""
    
    # Get file size for progress calculation
    file_size = os.path.getsize(file_path)
    uploaded_size = 0
    start_time = time.time()
    last_update_time = start_time
    
    # Create progress callback
    async def progress_callback(current, total):
        nonlocal uploaded_size, last_update_time
        
        # Calculate progress
        uploaded_size = current
        
        # Only update every 2 seconds to avoid flooding
        current_time = time.time()
        if (current_time - last_update_time) < 2:
            return
            
        last_update_time = current_time
        
        # Calculate speed and ETA
        elapsed_time = current_time - start_time
        if elapsed_time > 0:
            speed = uploaded_size / elapsed_time
            
            # ETA calculation
            remaining_size = total - uploaded_size
            eta = remaining_size / speed if speed > 0 else 0
            
            # Progress percentage
            percentage = (uploaded_size / total) * 100
            
            # Progress bar
            bar_length = 10
            filled_length = int(bar_length * uploaded_size // total)
            progress_bar = '█' * filled_length + '░' * (bar_length - filled_length)
            
            try:
                await message.edit(
                    f"📤 **Uploading...**\n\n"
                    f"**File:** {os.path.basename(file_path)}\n"
                    f"**Progress:** {percentage:.1f}%\n"
                    f"{progress_bar}\n"
                    f"**Speed:** {format_size(speed)}/s\n"
                    f"**Uploaded:** {format_size(uploaded_size)} / {format_size(total)}\n"
                    f"**ETA:** {format_time(eta)}"
                )
            except MessageNotModified:
                pass
    
    try:
        # Upload based on mode
        if upload_mode == "video" and file_path.lower().endswith((".mp4", ".mkv", ".avi", ".webm")):
            video_args = {
                "chat_id": chat_id,
                "video": file_path,
                "caption": caption,
                "supports_streaming": True,
                "progress": progress_callback
            }
            
            # Add optional parameters only if they have valid values
            if duration is not None:
                video_args["duration"] = duration
            if width is not None:
                video_args["width"] = width
            if height is not None:
                video_args["height"] = height
            if thumb:
                video_args["thumb"] = thumb
                
            sent = await client.send_video(**video_args)

            # Keep a backup copy in the dump channel as well as the user's chat.
            if chat_id != DUMP_CHAT_ID:
                dump_args = dict(video_args)
                dump_args["chat_id"] = DUMP_CHAT_ID
                dump_args.pop("progress", None)
                try:
                    await client.send_video(**dump_args)
                    logger.info("Video backup uploaded to dump channel")
                except Exception as dump_error:
                    logger.error(f"Dump channel video upload failed: {dump_error}")

            return sent
        else:
            document_args = {
                "chat_id": chat_id,
                "document": file_path,
                "caption": caption,
                "force_document": True,
                "progress": progress_callback
            }
            
            if thumb:
                document_args["thumb"] = thumb
                
            sent = await client.send_document(**document_args)

            # Keep a backup copy in the dump channel as well as the user's chat.
            if chat_id != DUMP_CHAT_ID:
                dump_args = dict(document_args)
                dump_args["chat_id"] = DUMP_CHAT_ID
                dump_args.pop("progress", None)
                try:
                    await client.send_document(**dump_args)
                    logger.info("Document backup uploaded to dump channel")
                except Exception as dump_error:
                    logger.error(f"Dump channel document upload failed: {dump_error}")

            return sent
    except Exception as e:
        logger.error(f"Upload error: {e}")
        # If thumb causes issues, retry without it
        if "thumb" in str(e).lower():
            logger.info("Retrying upload without thumbnail...")
            return await upload_file_with_progress(
                client, message, file_path, chat_id, 
                caption + "\n\n(Uploaded without thumbnail due to error)",
                upload_mode, None, duration, width, height
            )
        raise


# Dump Channel Configuration
# Use the configured dump channel already declared near the top of this file.
DUMP_CHANNEL_ID = DUMP_CHAT_ID


async def process_download(client, message, url, url_id, format_id, user_id, cancel_event):
    try:
        user_data = await db.get_user(user_id)
        if not user_data:
            await message.edit("❌ User data not found.")
            return

        await db.update_url_status(url_id, "downloading")

        try:
            download_result = await yt_helper.download_video(
                url=url,
                format_id=format_id,
                cancel_event=cancel_event
            )

            if cancel_event.is_set():
                await message.edit("✖️ Download cancelled by user")
                return

            if not download_result["success"]:
                await message.edit(
                    f"❌ Download failed: {download_result.get('error', 'Unknown error')}"
                )
                return

            file_path = download_result["file_path"]
            title = download_result["title"]

            await message.edit(
                f"✅ **Download Complete!**\n\n"
                f"**Title:** {title}\n"
                f"📤 Processing upload..."
            )

            upload_mode = user_data.get("upload_mode", DEFAULT_UPLOAD_MODE)
            split_enabled = user_data.get("split_enabled", DEFAULT_SPLIT_SETTING)
            caption_enabled = user_data.get("caption_enabled", False)
            custom_caption = user_data.get("caption") if caption_enabled else None
            custom_thumbnail_file_id = user_data.get("thumbnail")
            generate_screenshots = user_data.get("generate_screenshots", False)
            generate_sample_video = user_data.get("generate_sample_video", False)

            file_size = os.path.getsize(file_path)
            file_paths = [file_path]

            original_metadata = {
                "width": None,
                "height": None,
                "duration": 0
            }

            if upload_mode == "video" and file_path.lower().endswith(
                (".mp4", ".mkv", ".avi", ".webm")
            ):
                original_metadata = await extract_video_metadata(file_path)

            part_metadata = {}

            if file_size > MAX_FILE_SIZE and split_enabled:
                await message.edit(
                    f"📦 **Splitting file...**\n\n"
                    f"File size: {format_size(file_size)} exceeds Telegram limit.\n"
                    f"Splitting into smaller parts."
                )

                file_paths = await yt_helper.split_file(file_path)

                if upload_mode == "video" and original_metadata["duration"] > 0:
                    for i, part_path in enumerate(file_paths):
                        part_size = os.path.getsize(part_path)

                        part_meta = await extract_video_metadata(part_path)

                        if part_meta["duration"] == 0:
                            size_ratio = part_size / file_size
                            estimated_duration = int(
                                original_metadata["duration"] * size_ratio
                            )
                            part_meta["duration"] = estimated_duration

                        part_metadata[part_path] = {
                            "duration": part_meta["duration"],
                            "width": part_meta["width"] or original_metadata["width"],
                            "height": part_meta["height"] or original_metadata["height"],
                            "size": part_size
                        }

            caption = f"**{title}**"

            if custom_caption:
                caption = f"{caption}\n\n{custom_caption}"

            uploaded_files = []
            generated_thumbnails = []
            screenshots = []
            sample_path = None
            custom_thumbnail_path = None

            if custom_thumbnail_file_id:
                try:
                    await message.edit(
                        f"📤 **Preparing Upload...**\n\n"
                        f"Downloading custom thumbnail..."
                    )

                    thumb_dir = os.path.join(
                        os.getcwd(), "downloads", "thumbnails"
                    )
                    os.makedirs(thumb_dir, exist_ok=True)

                    custom_thumbnail_path = os.path.join(
                        thumb_dir,
                        f"thumb_{user_id}_{int(time.time())}.jpg"
                    )

                    await client.download_media(
                        custom_thumbnail_file_id,
                        custom_thumbnail_path
                    )

                    if os.path.exists(custom_thumbnail_path):
                        generated_thumbnails.append(custom_thumbnail_path)

                except Exception as e:
                    logger.error(f"Failed to download custom thumbnail: {e}")
                    custom_thumbnail_path = None

            # Upload all main files
            for i, part_path in enumerate(file_paths):

                width = original_metadata["width"]
                height = original_metadata["height"]
                duration = original_metadata["duration"]
                part_size = os.path.getsize(part_path)

                if part_path in part_metadata:
                    width = part_metadata[part_path]["width"]
                    height = part_metadata[part_path]["height"]
                    duration = part_metadata[part_path]["duration"]
                    part_size = part_metadata[part_path]["size"]

                part_caption = caption

                if len(file_paths) > 1:
                    part_duration_str = (
                        format_time(duration) if duration else "Unknown"
                    )
                    part_size_str = format_size(part_size)

                    part_caption = (
                        f"{caption}\n\n"
                        f"Part {i+1}/{len(file_paths)}\n"
                        f"Duration: {part_duration_str}\n"
                        f"Size: {part_size_str}"
                    )

                current_thumbnail = None

                if custom_thumbnail_path and os.path.exists(custom_thumbnail_path):
                    current_thumbnail = custom_thumbnail_path

                    await message.edit(
                        f"📤 **Starting Upload...**\n\n"
                        f"File: {os.path.basename(part_path)}\n"
                        f"Part: {i+1}/{len(file_paths)}\n"
                        f"Size: {format_size(part_size)}\n"
                        f"Using custom thumbnail"
                    )

                else:
                    await message.edit(
                        f"📤 **Preparing Upload...**\n\n"
                        f"File: {os.path.basename(part_path)}\n"
                        f"Part: {i+1}/{len(file_paths)}\n"
                        f"Size: {format_size(part_size)}\n"
                        f"Generating unique thumbnail..."
                    )

                    if upload_mode == "video":
                        try:
                            current_thumbnail = await yt_helper.generate_thumbnail(
                                part_path
                            )

                            if current_thumbnail and os.path.exists(current_thumbnail):
                                generated_thumbnails.append(current_thumbnail)
                            else:
                                logger.warning(
                                    f"Failed to generate thumbnail for part {i+1}"
                                )

                        except Exception as e:
                            logger.error(
                                f"Error generating thumbnail for part {i+1}: {e}"
                            )

                await message.edit(
                    f"📤 **Starting Upload...**\n\n"
                    f"File: {os.path.basename(part_path)}\n"
                    f"Part: {i+1}/{len(file_paths)}\n"
                    f"Size: {format_size(part_size)}"
                )

                try:
                    # Main user upload + Dump Channel backup
                    # Dump backup is handled inside upload_file_with_progress.
                    sent_message = await upload_file_with_progress(
                        client=client,
                        message=message,
                        file_path=part_path,
                        chat_id=user_id,
                        caption=part_caption,
                        upload_mode=upload_mode,
                        thumb=current_thumbnail,
                        duration=duration,
                        width=width,
                        height=height
                    )

                    uploaded_files.append(sent_message.id)

                    logger.info(
                        f"User and dump upload processed for part {i+1}"
                    )

                except Exception as e:
                    logger.error(f"Error uploading file: {e}")

                    await client.send_message(
                        chat_id=user_id,
                        text=f"❌ Error uploading part {i+1}: {str(e)}"
                    )

            # Generate and send screenshots
            if generate_screenshots and upload_mode == "video":
                await message.edit("🖼️ **Generating screenshots...**")

                screenshots = await yt_helper.generate_screenshots(file_path) or []

                if screenshots:
                    media_group = []

                    for i, ss_path in enumerate(screenshots[:10]):
                        if os.path.exists(ss_path):
                            media_group.append(
                                types.InputMediaPhoto(
                                    media=ss_path,
                                    caption=f"Screenshot {i+1}" if i == 0 else ""
                                )
                            )

                    if media_group:
                        # Send screenshots to user
                        await client.send_media_group(user_id, media_group)

                        # Send screenshots to Dump Channel
                        try:
                            dump_media_group = []

                            for i, ss_path in enumerate(screenshots[:10]):
                                if os.path.exists(ss_path):
                                    dump_media_group.append(
                                        types.InputMediaPhoto(
                                            media=ss_path,
                                            caption=(
                                                f"📸 {title}\nScreenshot {i+1}"
                                                if i == 0 else ""
                                            )
                                        )
                                    )

                            if dump_media_group:
                                await client.send_media_group(
                                    DUMP_CHANNEL_ID,
                                    dump_media_group
                                )

                            logger.info("Screenshots uploaded to Dump Channel")

                        except Exception as dump_error:
                            logger.error(
                                f"Dump screenshots upload failed: {dump_error}"
                            )

            # Generate and send sample video
            if generate_sample_video and upload_mode == "video":
                await message.edit("🎬 **Generating sample video...**")

                sample_path = await yt_helper.generate_sample_video(file_path)

                if sample_path and os.path.exists(sample_path):
                    sample_metadata = await extract_video_metadata(sample_path)

                    if sample_metadata["duration"] == 0:
                        sample_metadata["duration"] = 20

                    if not sample_metadata["width"]:
                        sample_metadata["width"] = original_metadata["width"]

                    if not sample_metadata["height"]:
                        sample_metadata["height"] = original_metadata["height"]

                    sample_thumbnail = None

                    if custom_thumbnail_path and os.path.exists(custom_thumbnail_path):
                        sample_thumbnail = custom_thumbnail_path
                    else:
                        try:
                            sample_thumbnail = await yt_helper.generate_thumbnail(
                                sample_path
                            )

                            if sample_thumbnail and os.path.exists(sample_thumbnail):
                                generated_thumbnails.append(sample_thumbnail)

                        except Exception as e:
                            logger.error(
                                f"Error generating thumbnail for sample video: {e}"
                            )

                    # Sample video to user and Dump Channel
                    await upload_file_with_progress(
                        client=client,
                        message=message,
                        file_path=sample_path,
                        chat_id=user_id,
                        caption=f"📽️ **Sample video of:** {title}",
                        upload_mode="video",
                        thumb=sample_thumbnail,
                        duration=sample_metadata["duration"],
                        width=sample_metadata["width"],
                        height=sample_metadata["height"]
                    )

            # Final completion message
            total_size_str = format_size(
                sum(os.path.getsize(path) for path in file_paths)
            )

            total_duration_str = (
                format_time(original_metadata["duration"])
                if original_metadata["duration"] else "Unknown"
            )

            await message.edit(
                f"✅ **Download and upload completed!**\n\n"
                f"**Title:** {title}\n"
                f"**Format:** {format_id}\n"
                f"**Total Size:** {total_size_str}\n"
                f"**Duration:** {total_duration_str}\n"
                f"**Parts:** {len(file_paths)}"
            )

            await db.update_url_status(url_id, "completed")

            # Cleanup files
            cleanup_file_list = []

            if file_path and os.path.exists(file_path):
                cleanup_file_list.append(file_path)

            for part_path in file_paths:
                if part_path != file_path and os.path.exists(part_path):
                    cleanup_file_list.append(part_path)

            for thumb in generated_thumbnails:
                if thumb and os.path.exists(thumb):
                    cleanup_file_list.append(thumb)

            for ss in screenshots:
                if ss and os.path.exists(ss):
                    cleanup_file_list.append(ss)

            if sample_path and os.path.exists(sample_path):
                cleanup_file_list.append(sample_path)

            yt_helper.cleanup_files(cleanup_file_list)

        except Exception as e:
            logger.error(f"Error in process_download: {e}")

            await message.edit(
                f"❌ An error occurred: {str(e)}"
            )

            await db.update_url_status(url_id, "failed")

        finally:
            if url_id in active_downloads:
                del active_downloads[url_id]

    except Exception as e:
        logger.error(f"Unexpected error: {e}")


# Cleanup function to remove temporary files
def cleanup_files(file_paths):
    for file_path in file_paths if isinstance(file_paths, list) else [file_paths]:
        try:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
                logger.info(f"Removed file: {file_path}")
        except Exception as e:
            logger.error(f"Error removing file {file_path}: {e}")


# Main function
async def main():
    await app.start()
    logger.info("Bot started")

    try:
        await idle()
    finally:
        await app.stop()
        db.close()
        logger.info("Bot stopped")


if __name__ == "__main__":
    from pyrogram import idle

    loop = asyncio.get_event_loop()

    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
            
