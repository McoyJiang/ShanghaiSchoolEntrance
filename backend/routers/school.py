"""
学校路由
处理学校数据查询相关接口
"""
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from core.dependencies import get_school_provider
from services.school_service import SchoolService

router = APIRouter(prefix="/api", tags=["学校数据"])


def get_school_service() -> SchoolService:
    """获取学校服务实例"""
    return SchoolService(get_school_provider())


@router.get("/schools")
async def get_schools(
    district: Optional[str] = None,
    town: Optional[str] = None,
    school_type: Optional[str] = None,
    school_period: Optional[str] = None
):
    """获取学校列表，支持按区域、乡镇、学校类型、学段筛选。默认返回所有学校"""
    service = get_school_service()
    filtered_schools = service.get_schools_by_filter(
        district=district,
        town=town,
        school_type=school_type,
        school_period=school_period
    )
    
    # 获取筛选参数
    filter_district = district if district else None
    
    return JSONResponse(
        content={
            "code": 200,
            "message": "success",
            "data": filtered_schools,
            "filter": {
                "district": filter_district,
                "town": town,
                "school_type": school_type,
                "school_period": school_period
            }
        }
    )


@router.get("/districts")
async def get_districts():
    """获取所有区域（区）列表"""
    service = get_school_service()
    districts = service.get_districts()
    
    return JSONResponse(
        content={
            "code": 200,
            "message": "success",
            "data": districts
        }
    )


@router.get("/towns")
async def get_towns(district: Optional[str] = None):
    """获取乡镇列表，可按区域筛选"""
    service = get_school_service()
    towns = service.get_towns(district=district)
    
    # 如果没有指定区域，默认返回嘉定区的乡镇
    filter_district = district if district else "嘉定区"
    
    return JSONResponse(
        content={
            "code": 200,
            "message": "success",
            "data": towns,
            "district": filter_district
        }
    )


@router.get("/school_types")
async def get_school_types():
    """获取所有学校类型列表"""
    service = get_school_service()
    types = service.get_school_types()
    
    return JSONResponse(
        content={
            "code": 200,
            "message": "success",
            "data": types
        }
    )


@router.get("/school_periods")
async def get_school_periods():
    """获取所有学段列表"""
    service = get_school_service()
    periods = service.get_school_periods()
    
    return JSONResponse(
        content={
            "code": 200,
            "message": "success",
            "data": periods
        }
    )


@router.get("/schools/{school_id}")
async def get_school_detail(school_id: str):
    """获取单个学校的详细信息（包含招生学区信息）"""
    service = get_school_service()
    school = service.get_school_detail_with_enrollment(school_id)
    
    if school:
        return JSONResponse(
            content={
                "code": 200,
                "message": "success",
                "data": school
            }
        )
    else:
        return JSONResponse(
            status_code=404,
            content={
                "code": 404,
                "message": "学校不存在",
                "data": None
            }
        )
