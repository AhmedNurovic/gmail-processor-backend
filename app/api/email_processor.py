#!/usr/bin/env python3
"""
Email Processor API Endpoints

This module provides API endpoints for managing the background email processing system.
It allows users to trigger manual email processing, check processing status, and manage
the background processing task.

Key Features:
- Manual email processing trigger
- Background task management
- Processing status and statistics
- Error reporting and monitoring
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Dict, Any
import logging

from app.core import get_db
from app.api.auth import get_current_user
from app.services.email_processor import get_email_processor, process_emails_now, process_user_emails_now

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/email-processor", tags=["email-processor"])

@router.post("/process-now")
async def trigger_email_processing(
    current_user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """
    Trigger immediate email processing for all connected accounts.
    
    This endpoint manually triggers the email processing workflow for all
    Google accounts with Gmail permissions. It performs the complete workflow:
    - Fetch unread emails from Gmail
    - AI classification and summarization
    - Save to processed_emails table
    - Archive processed emails
    
    Returns:
        Dict[str, Any]: Processing results and statistics
    """
    try:
        logger.info(f"Manual email processing triggered by user {current_user_id}")
        
        # Process emails only for the current user's accounts
        results = await process_user_emails_now(current_user_id)
        
        # Add user context to results
        results["triggered_by"] = current_user_id
        results["processing_type"] = "manual"
        
        logger.info(f"Manual processing completed for user {current_user_id}: {results.get('total_processed', 0)} emails processed")
        
        return {
            "success": True,
            "message": "Email processing completed successfully",
            "results": results
        }
        
    except Exception as e:
        logger.error(f"Manual email processing failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Email processing failed: {str(e)}"
        )

@router.get("/status")
async def get_processing_status(
    current_user_id: str = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get the current status of the background email processing system.
    
    Returns information about:
    - Whether background processing is running
    - Processing interval configuration
    - Last processing results
    - System health status
    
    Returns:
        Dict[str, Any]: Current processing status and configuration
    """
    try:
        processor = get_email_processor()
        
        status = {
            "background_processing_active": processor.is_running,
            "processing_interval_seconds": processor.processing_interval,
            "batch_size": processor.batch_size,
            "system_status": "healthy" if processor.is_running else "stopped"
        }
        
        return {
            "success": True,
            "status": status
        }
        
    except Exception as e:
        logger.error(f"Failed to get processing status: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get status: {str(e)}"
        )

@router.post("/start-background")
async def start_background_processing(
    background_tasks: BackgroundTasks,
    current_user_id: str = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Start the background email processing task.
    
    This starts a background task that continuously processes emails
    at regular intervals for all connected Google accounts.
    
    Note: This should typically be started automatically when the
    application starts, but this endpoint allows manual control.
    
    Returns:
        Dict[str, Any]: Success confirmation
    """
    try:
        processor = get_email_processor()
        
        if processor.is_running:
            return {
                "success": True,
                "message": "Background processing is already running",
                "status": "already_active"
            }
        
        # Start background processing
        background_tasks.add_task(processor.start_background_processing)
        
        logger.info(f"Background email processing started by user {current_user_id}")
        
        return {
            "success": True,
            "message": "Background email processing started successfully",
            "status": "started"
        }
        
    except Exception as e:
        logger.error(f"Failed to start background processing: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to start background processing: {str(e)}"
        )

@router.post("/stop-background")
async def stop_background_processing(
    current_user_id: str = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Stop the background email processing task.
    
    This stops the continuous background processing of emails.
    Manual processing can still be triggered via /process-now.
    
    Returns:
        Dict[str, Any]: Success confirmation
    """
    try:
        processor = get_email_processor()
        
        if not processor.is_running:
            return {
                "success": True,
                "message": "Background processing is already stopped",
                "status": "already_stopped"
            }
        
        # Stop background processing
        processor.stop_background_processing()
        
        logger.info(f"Background email processing stopped by user {current_user_id}")
        
        return {
            "success": True,
            "message": "Background email processing stopped successfully",
            "status": "stopped"
        }
        
    except Exception as e:
        logger.error(f"Failed to stop background processing: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to stop background processing: {str(e)}"
        )

@router.get("/configuration")
async def get_processor_configuration(
    current_user_id: str = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get the current email processor configuration.
    
    Returns configuration details like processing intervals,
    batch sizes, and other system parameters.
    
    Returns:
        Dict[str, Any]: Current processor configuration
    """
    try:
        processor = get_email_processor()
        
        configuration = {
            "processing_interval_seconds": processor.processing_interval,
            "batch_size": processor.batch_size,
            "background_processing_active": processor.is_running,
            "features": {
                "ai_classification": True,
                "ai_summarization": True,
                "automatic_archiving": True,
                "refresh_token_management": True,
                "error_handling": True,
                "batch_processing": True
            }
        }
        
        return {
            "success": True,
            "configuration": configuration
        }
        
    except Exception as e:
        logger.error(f"Failed to get processor configuration: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get configuration: {str(e)}"
        )

@router.put("/configuration")
async def update_processor_configuration(
    config_update: Dict[str, Any],
    current_user_id: str = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update email processor configuration.
    
    Allows updating configuration parameters like:
    - processing_interval_seconds: How often to process emails
    - batch_size: Maximum emails to process per batch
    
    Args:
        config_update: Dictionary with configuration updates
    
    Returns:
        Dict[str, Any]: Updated configuration
    """
    try:
        processor = get_email_processor()
        
        # Update allowed configuration parameters
        if "processing_interval_seconds" in config_update:
            interval = config_update["processing_interval_seconds"]
            if isinstance(interval, int) and 60 <= interval <= 3600:  # 1 minute to 1 hour
                processor.processing_interval = interval
                logger.info(f"Processing interval updated to {interval}s by user {current_user_id}")
            else:
                raise ValueError("Processing interval must be between 60 and 3600 seconds")
        
        if "batch_size" in config_update:
            batch_size = config_update["batch_size"]
            if isinstance(batch_size, int) and 1 <= batch_size <= 100:
                processor.batch_size = batch_size
                logger.info(f"Batch size updated to {batch_size} by user {current_user_id}")
            else:
                raise ValueError("Batch size must be between 1 and 100")
        
        # Return updated configuration
        updated_config = {
            "processing_interval_seconds": processor.processing_interval,
            "batch_size": processor.batch_size,
            "background_processing_active": processor.is_running
        }
        
        return {
            "success": True,
            "message": "Configuration updated successfully",
            "configuration": updated_config
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to update processor configuration: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update configuration: {str(e)}"
        )
