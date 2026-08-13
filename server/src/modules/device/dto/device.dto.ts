import {
  IsInt, Min, IsString, IsNotEmpty, IsIn, IsOptional, MaxLength, IsDateString,
} from 'class-validator';
import { ApiProperty, PartialType } from '@nestjs/swagger';
import { Type } from 'class-transformer';

/** 设备状态枚举：1=正常 0=停用 */
const DEVICE_STATUSES = [0, 1];

/**
 * 新增设备 DTO
 * 覆盖设备名称、编号、类型、状态、位置、负责人、购置日期和备注
 */
export class CreateDeviceDto {
  @ApiProperty({ description: '设备名称', example: '研发服务器-DELL-R740' })
  @IsString({ message: '设备名称必须为字符串' })
  @IsNotEmpty({ message: '设备名称不能为空' })
  @MaxLength(100, { message: '设备名称最多100个字符' })
  name: string;

  @ApiProperty({ description: '设备编号（唯一标识）', example: 'ASSET-2026-001' })
  @IsString({ message: '设备编号必须为字符串' })
  @IsNotEmpty({ message: '设备编号不能为空' })
  @MaxLength(50, { message: '设备编号最多50个字符' })
  code: string;

  @ApiProperty({ description: '设备类型', example: '服务器' })
  @IsString({ message: '设备类型必须为字符串' })
  @IsNotEmpty({ message: '设备类型不能为空' })
  @MaxLength(50, { message: '设备类型最多50个字符' })
  type: string;

  @ApiProperty({ description: '状态：1=正常 0=停用', example: 1, default: 1 })
  @Type(() => Number)
  @IsInt({ message: '状态必须为整数' })
  @IsIn(DEVICE_STATUSES, { message: '状态必须为 1（正常）或 0（停用）' })
  status: number;

  @ApiProperty({ description: '存放位置', required: false, example: '3楼机房-A柜' })
  @IsOptional()
  @IsString({ message: '存放位置必须为字符串' })
  @MaxLength(200, { message: '存放位置最多200个字符' })
  location?: string;

  @ApiProperty({ description: '负责人', required: false, example: '张三' })
  @IsOptional()
  @IsString({ message: '负责人必须为字符串' })
  @MaxLength(50, { message: '负责人最多50个字符' })
  responsible?: string;

  @ApiProperty({ description: '购置日期（YYYY-MM-DD）', required: false, example: '2026-01-15' })
  @IsOptional()
  @IsDateString({}, { message: '购置日期格式不正确，需为 YYYY-MM-DD' })
  purchaseDate?: string;

  @ApiProperty({ description: '备注', required: false, example: 'CPU 48核 / 内存 256GB' })
  @IsOptional()
  @IsString({ message: '备注必须为字符串' })
  @MaxLength(500, { message: '备注最多500个字符' })
  remark?: string;
}

/**
 * 更新设备 DTO
 * PartialType 将父类所有字段标记为可选，支持部分更新，额外要求 id
 */
export class UpdateDeviceDto extends PartialType(CreateDeviceDto) {
  @ApiProperty({ description: '设备 ID', example: 1 })
  @Type(() => Number)
  @IsInt({ message: 'id 必须为整数' })
  @Min(1, { message: 'id 必须大于 0' })
  id: number;
}
