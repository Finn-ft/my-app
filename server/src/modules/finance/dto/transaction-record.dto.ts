import {
  IsInt, Min, Max, IsString, IsIn, IsNumber, IsOptional, MaxLength, IsDateString,
  ValidatorConstraint, ValidatorConstraintInterface, ValidationArguments, Validate,
} from 'class-validator';
import { ApiProperty } from '@nestjs/swagger';
import { Type } from 'class-transformer';

/** 收入分类枚举 */
const INCOME_CATEGORIES = ['工资', '奖金', '兼职', '投资', '报销', '其他'];
/** 支出分类枚举 */
const EXPENSE_CATEGORIES = ['餐饮', '交通', '购物', '住房', '娱乐', '医疗', '教育', '其他'];
/** 全部有效分类（收入 + 支出） */
const ALL_CATEGORIES = [...INCOME_CATEGORIES, ...EXPENSE_CATEGORIES];

/**
 * 自定义校验：分类名称必须与收支类型匹配
 * 防止出现 type=1（收入）但 category='餐饮'（支出分类）的数据不一致
 */
@ValidatorConstraint({ name: 'categoryMatchesType', async: false })
class CategoryMatchesTypeConstraint implements ValidatorConstraintInterface {
  validate(category: string, args: ValidationArguments) {
    const dto = args.object as any;
    const typeNum = Number(dto.type);
    if (typeNum === 1) return INCOME_CATEGORIES.includes(category);
    if (typeNum === 2) return EXPENSE_CATEGORIES.includes(category);
    return false;
  }
  defaultMessage() {
    return '分类名称与收支类型不匹配 — 收入分类：工资/奖金/兼职/投资/报销/其他；支出分类：餐饮/交通/购物/住房/娱乐/医疗/教育/其他';
  }
}

/**
 * 月度汇总查询 DTO
 * 追溯：SRS 3.5.1 汇总统计
 */
export class SummaryQueryDto {
  @ApiProperty({ description: '统计年份', example: 2026, minimum: 2000, maximum: 2099 })
  @Type(() => Number)
  @IsInt({ message: '年份必须为整数' })
  @Min(2000, { message: '年份范围必须为2000-2099' })
  @Max(2099, { message: '年份范围必须为2000-2099' })
  year: number;

  @ApiProperty({ description: '统计月份', example: 7, minimum: 1, maximum: 12 })
  @Type(() => Number)
  @IsInt({ message: '月份必须为整数' })
  @Min(1, { message: '月份范围必须为1-12' })
  @Max(12, { message: '月份范围必须为1-12' })
  month: number;
}

/**
 * 新增收支记录 DTO
 * 追溯：SRS 3.5.1 新增 + LLD 5.5
 */
export class CreateTransactionRecordDto {
  @ApiProperty({ description: '交易金额（元），必须 > 0 且 ≤ 9999999999.99，最多两位小数', example: 100.5 })
  @Type(() => Number)
  @IsNumber({ maxDecimalPlaces: 2 }, { message: '金额最多保留两位小数' })
  @Min(0.01, { message: '金额必须大于 0' })
  @Max(9999999999.99, { message: '金额最大为 9999999999.99' })
  amount: number;

  @ApiProperty({ description: '收支类型：1=收入 2=支出', example: 1 })
  @Type(() => Number)
  @IsInt({ message: '类型必须为整数' })
  @IsIn([1, 2], { message: '类型必须为 1（收入）或 2（支出）' })
  type: number;

  @ApiProperty({ description: '分类名称，须与收支类型匹配 — 收入：工资/奖金/兼职/投资/报销/其他；支出：餐饮/交通/购物/住房/娱乐/医疗/教育/其他', example: '工资' })
  @IsString({ message: '分类名称必须为字符串' })
  @IsIn(ALL_CATEGORIES, { message: '分类名称不在允许范围内' })
  @MaxLength(20, { message: '分类名称最多20个字符' })
  @Validate(CategoryMatchesTypeConstraint)
  category: string;

  @ApiProperty({ description: '交易发生日期（YYYY-MM-DD）', example: '2026-07-15' })
  @IsDateString({}, { message: '交易日期格式不正确，需为 YYYY-MM-DD' })
  transDate: string;

  @ApiProperty({ description: '备注，最多200字', required: false, example: '午餐' })
  @IsOptional()
  @IsString({ message: '备注必须为字符串' })
  @MaxLength(200, { message: '备注最多200个字符' })
  remark?: string;
}

/**
 * 更新收支记录 DTO
 * 继承新增字段，额外要求 id
 * 追溯：SRS 3.5.1 编辑 + LLD 5.6
 */
export class UpdateTransactionRecordDto extends CreateTransactionRecordDto {
  @ApiProperty({ description: '记录 ID', example: 1 })
  @Type(() => Number)
  @IsInt({ message: 'id 必须为整数' })
  @Min(1, { message: 'id 必须大于 0' })
  id: number;
}
