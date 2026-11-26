from typing import List, Literal, Optional
from pydantic import BaseModel, Field

# 定义统一的枚举类型
MuscleGroup = Literal["chest", "back", "legs", "shoulders", "arms", "core"]
EquipmentType = Literal["barbell", "dumbbell", "machine"]

class UserProfile(BaseModel):
    weight : float = Field(..., gt=0, description="体重（千克）")
    height : float = Field(..., gt=0, description="身高（厘米）")
    goal : Literal["hypertrophy", "fat_loss", "strength"] = Field(..., description="健身目标")
    age : Optional[int] = Field(None, ge=0, description="年龄")
    available_equipment: List[EquipmentType] = Field(
        default_factory= list,
        description="用户健身房可用的器械类型"
    )
    banned_exercises: List[str] = Field(
        default_factory=list,
        description="用户不适合或有伤痛的动作名称"
    )

# ================= 2. 宏观层：周计划（只管练什么部位、用什么器械、哪天休息） =================
class DailySplit(BaseModel):
    day: int = Field(ge=1, le=7, description="第几天，1到7")
    is_rest_day: bool = Field(default=False, description="是否为休息日")
    target_muscles: List[MuscleGroup] = Field(
        default_factory=list,
        description="当天目标训练肌群，休息日为空列表"
    )
    preferred_equipment: List[EquipmentType] = Field(
        default_factory=list,
        description="当天计划主要使用的器械，休息日为空列表"
    )
    note: Optional[str] = Field(default=None, description="当天安排简述，如'推日-侧重上胸'")

class WeeklyPlan(BaseModel):
    summary: str = Field(description="本周分化思路总结，例如'练三休一三分化'")
    schedule: List[DailySplit] = Field(min_length=7, max_length=7)

# ================= 3. 微观层：日计划（根据检索到的动作，安排组数和次数） =================
class ExerciseItem(BaseModel):
    name: str = Field(description="动作名称，必须来自检索到的候选动作库")
    muscle_group: MuscleGroup
    equipment: EquipmentType
    sets: int = Field(..., ge=1, description="组数")
    reps: int = Field(..., ge=1, description="次数")
    rest_seconds: int = Field(default=90, description="组间休息秒数")
    comments : str = Field(..., description="动作说明")

class DailyWorkoutPlan(BaseModel):
    day: int = Field(ge=1, le=7)
    target_muscles: List[MuscleGroup]
    exercises: List[ExerciseItem] = Field(min_length=1, description="当天具体训练动作列表")
    coach_tips: Optional[str] = Field(default=None, description="当天训练注意事项")