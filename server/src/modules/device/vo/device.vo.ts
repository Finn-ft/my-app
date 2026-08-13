import { ApiProperty } from '@nestjs/swagger';

/**
 * 设备响应 VO
 * 设备管理模块对外暴露的设备数据结构，不含敏感字段
 */
export class DeviceVo {
  @ApiProperty({ description: '设备 ID' })
  id: number;

  @ApiProperty({ description: '设备名称' })
  name: string;

  @ApiProperty({ description: '设备编号' })
  code: string;

  @ApiProperty({ description: '设备类型' })
  type: string;

  @ApiProperty({ description: '状态：1=正常 0=停用' })
  status: number;

  @ApiProperty({ description: '存放位置', nullable: true })
  location: string | null;

  @ApiProperty({ description: '负责人', nullable: true })
  responsible: string | null;

  @ApiProperty({ description: '购置日期', nullable: true })
  purchaseDate: string | null;

  @ApiProperty({ description: '备注', nullable: true })
  remark: string | null;

  @ApiProperty({ description: '创建时间' })
  createTime: string;

  @ApiProperty({ description: '更新时间' })
  updateTime: string;
}
